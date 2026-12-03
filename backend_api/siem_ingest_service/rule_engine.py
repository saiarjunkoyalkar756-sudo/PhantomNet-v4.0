"""Enterprise SIEM multi-format log normalizer and Sigma-style rule engine."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable, Sequence

SYSLOG_RE = re.compile(
    r"^(?:<\d+>)?(?P<host>[A-Za-z0-9._-]+)\s+(?P<process>[A-Za-z0-9._/-]+)(?:\[\d+\])?:\s+(?P<msg>.+)$"
)
IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


@dataclass(frozen=True)
class NormalizedSiemEvent:
    """Canonical SIEM event produced from heterogeneous log sources."""

    tenant_id: str
    source_format: str
    event_type: str
    severity: str
    timestamp: datetime
    src_ip: str | None = None
    actor: str | None = None
    action: str | None = None
    message: str = ""
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SiemRule:
    """Sigma-style declarative detection rule."""

    rule_id: str
    title: str
    severity: str
    mitre_technique: str
    field_equals: dict[str, str] = field(default_factory=dict)
    field_contains: dict[str, str] = field(default_factory=dict)
    field_in: dict[str, frozenset[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class SiemDetection:
    """Alert generated when a normalized SIEM event matches a rule."""

    tenant_id: str
    rule_id: str
    title: str
    severity: str
    mitre_technique: str
    event: NormalizedSiemEvent


DEFAULT_ENTERPRISE_RULES: tuple[SiemRule, ...] = (
    SiemRule(
        rule_id="sigma-aws-iam-priv-esc",
        title="CloudTrail IAM Policy Attachment / Privilege Escalation",
        severity="high",
        mitre_technique="T1098",
        field_equals={"source_format": "cloudtrail"},
        field_in={"action": frozenset({"AttachUserPolicy", "AttachRolePolicy", "PutUserPolicy", "CreateAccessKey"})},
    ),
    SiemRule(
        rule_id="sigma-k8s-anonymous-cluster-access",
        title="Kubernetes Anonymous or Privileged API Access",
        severity="critical",
        mitre_technique="T1078",
        field_equals={"source_format": "k8s_audit", "actor": "system:anonymous"},
    ),
    SiemRule(
        rule_id="sigma-auth-failed-login",
        title="Authentication Failure / Potential Brute Force",
        severity="medium",
        mitre_technique="T1110",
        field_contains={"message": "failed password"},
    ),
)


def normalize_log_record(
    *,
    tenant_id: str,
    raw: str | dict[str, Any],
    source_format: str = "auto",
) -> NormalizedSiemEvent:
    """Normalize JSON, CloudTrail, Kubernetes Audit, CEF, or Syslog records."""
    now = datetime.now(timezone.utc)

    if isinstance(raw, str):
        stripped = raw.strip()
        if stripped.startswith("CEF:"):
            parts = stripped.split("|", 7)
            name = parts[4] if len(parts) > 4 else "cef_event"
            sev_raw = parts[6] if len(parts) > 6 else "5"
            ext = parts[7] if len(parts) > 7 else ""
            ip_match = IP_RE.search(ext)
            return NormalizedSiemEvent(
                tenant_id=tenant_id,
                source_format="cef",
                event_type=name,
                severity="high" if str(sev_raw) in {"7", "8", "9", "10"} else "medium",
                timestamp=now,
                src_ip=ip_match.group(0) if ip_match else None,
                action=name,
                message=ext,
                attributes={"cef_raw": stripped},
            )
        if stripped.startswith("{"):
            raw = json.loads(stripped)
        else:
            m = SYSLOG_RE.match(stripped)
            ip_match = IP_RE.search(stripped)
            return NormalizedSiemEvent(
                tenant_id=tenant_id,
                source_format="syslog",
                event_type=m.group("process") if m else "syslog_line",
                severity="medium" if "fail" in stripped.lower() or "error" in stripped.lower() else "info",
                timestamp=now,
                src_ip=ip_match.group(0) if ip_match else None,
                message=m.group("msg") if m else stripped,
                attributes={"host": m.group("host")} if m else {},
            )

    payload: dict[str, Any] = dict(raw)
    fmt = source_format
    if fmt == "auto":
        if "eventSource" in payload and "eventName" in payload:
            fmt = "cloudtrail"
        elif payload.get("kind") == "Event" and "auditID" in payload:
            fmt = "k8s_audit"
        else:
            fmt = "json"

    if fmt == "cloudtrail":
        user_identity = payload.get("userIdentity") or {}
        return NormalizedSiemEvent(
            tenant_id=tenant_id,
            source_format="cloudtrail",
            event_type=str(payload.get("eventSource", "aws")),
            severity="high" if payload.get("errorCode") else "info",
            timestamp=now,
            src_ip=payload.get("sourceIPAddress"),
            actor=user_identity.get("arn") or user_identity.get("userName"),
            action=payload.get("eventName"),
            message=f"{payload.get('eventSource')}:{payload.get('eventName')}",
            attributes=payload,
        )

    if fmt == "k8s_audit":
        user_info = payload.get("user") or {}
        return NormalizedSiemEvent(
            tenant_id=tenant_id,
            source_format="k8s_audit",
            event_type=str(payload.get("stage", "ResponseComplete")),
            severity="medium",
            timestamp=now,
            src_ip=(payload.get("sourceIPs") or [None])[0],
            actor=user_info.get("username"),
            action=payload.get("verb"),
            message=str(payload.get("requestURI", "")),
            attributes=payload,
        )

    return NormalizedSiemEvent(
        tenant_id=tenant_id,
        source_format="json",
        event_type=str(payload.get("event_type", "generic_json")),
        severity=str(payload.get("severity", "info")),
        timestamp=now,
        src_ip=payload.get("src_ip"),
        actor=payload.get("actor"),
        action=payload.get("action"),
        message=str(payload.get("message", "")),
        attributes=payload,
    )


class SiemRuleEngine:
    """Evaluates normalized SIEM events against Sigma-style detection rules."""

    def __init__(self, rules: Sequence[SiemRule] = DEFAULT_ENTERPRISE_RULES) -> None:
        self.rules = list(rules)

    def _event_field(self, event: NormalizedSiemEvent, key: str) -> str:
        if hasattr(event, key):
            val = getattr(event, key)
            return "" if val is None else str(val)
        return str(event.attributes.get(key, ""))

    def matches(self, event: NormalizedSiemEvent, rule: SiemRule) -> bool:
        for field_name, expected in rule.field_equals.items():
            if self._event_field(event, field_name).lower() != expected.lower():
                return False
        for field_name, needle in rule.field_contains.items():
            if needle.lower() not in self._event_field(event, field_name).lower():
                return False
        for field_name, allowed in rule.field_in.items():
            if self._event_field(event, field_name) not in allowed:
                return False
        return True

    def evaluate(self, events: Iterable[NormalizedSiemEvent]) -> list[SiemDetection]:
        detections: list[SiemDetection] = []
        for event in events:
            for rule in self.rules:
                if self.matches(event, rule):
                    detections.append(
                        SiemDetection(
                            tenant_id=event.tenant_id,
                            rule_id=rule.rule_id,
                            title=rule.title,
                            severity=rule.severity,
                            mitre_technique=rule.mitre_technique,
                            event=event,
                        )
                    )
        return detections
