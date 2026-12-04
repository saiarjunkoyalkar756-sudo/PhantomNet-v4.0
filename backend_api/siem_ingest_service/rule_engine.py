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
    SiemRule(
        rule_id="sigma-suricata-ids-alert",
        title="Suricata IDS High/Critical Network Alert",
        severity="high",
        mitre_technique="T1071",
        field_equals={"source_format": "suricata_eve", "event_type": "suricata_alert"},
        field_in={"severity": frozenset({"high", "critical"})},
    ),
    SiemRule(
        rule_id="sigma-linux-fim-critical-change",
        title="Linux File Integrity Monitoring (FIM) Critical File Change",
        severity="high",
        mitre_technique="T1565.001",
        field_equals={"event_type": "fim_change"},
        field_in={"severity": frozenset({"high", "critical"})},
    ),
    SiemRule(
        rule_id="sigma-linux-suspicious-process",
        title="Linux Suspicious Process Execution Telemetry",
        severity="high",
        mitre_technique="T1059.004",
        field_equals={"event_type": "process_telemetry"},
        field_in={"severity": frozenset({"high", "critical"})},
    ),
    SiemRule(
        rule_id="sigma-windows-service-installed",
        title="Windows New Service Installed (Event ID 7045)",
        severity="high",
        mitre_technique="T1543.003",
        field_equals={"event_type": "windows_service_installed"},
        field_in={"severity": frozenset({"high", "critical"})},
    ),
    SiemRule(
        rule_id="sigma-windows-failed-logon",
        title="Windows Failed Logon Activity (Event ID 4625)",
        severity="high",
        mitre_technique="T1110",
        field_equals={"event_type": "windows_failed_logon"},
        field_in={"severity": frozenset({"high", "critical"})},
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
        elif "event_type" in payload and payload.get("event_type") in {"alert", "dns", "http", "tls", "flow"} and (
            "src_ip" in payload or "dest_ip" in payload or "alert" in payload or "tls" in payload
        ):
            fmt = "suricata_eve"
        else:
            fmt = "json"

    if fmt == "suricata_eve":
        eve_type = str(payload.get("event_type", "flow")).lower()
        alert_obj = payload.get("alert") or {}
        tls_obj = payload.get("tls") or {}
        dns_obj = payload.get("dns") or {}
        http_obj = payload.get("http") or {}
        sev_num = int(alert_obj.get("severity", 3) or 3) if alert_obj else 3
        sev = "critical" if sev_num == 1 else "high" if sev_num == 2 else "info"
        msg = (
            alert_obj.get("signature")
            or dns_obj.get("rrname")
            or http_obj.get("url")
            or tls_obj.get("sni")
            or f"suricata:{eve_type}"
        )
        return NormalizedSiemEvent(
            tenant_id=tenant_id,
            source_format="suricata_eve",
            event_type=f"suricata_{eve_type}",
            severity=sev,
            timestamp=now,
            src_ip=payload.get("src_ip"),
            action=str(alert_obj.get("action") or eve_type),
            message=str(msg),
            attributes={
                **payload,
                "dest_ip": payload.get("dest_ip"),
                "dest_port": payload.get("dest_port"),
                "ja3_hash": (tls_obj.get("ja3") or {}).get("hash", ""),
                "tls_version": tls_obj.get("version", ""),
                "sni": tls_obj.get("sni", ""),
                "dns_query": dns_obj.get("rrname", ""),
                "signature_id": alert_obj.get("signature_id"),
            },
        )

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
        source_format=fmt,
        event_type=str(payload.get("event_type", "generic_json")),
        severity=str(payload.get("severity", "info")),
        timestamp=now,
        src_ip=payload.get("src_ip"),
        actor=payload.get("actor"),
        action=payload.get("action") or payload.get("change_type") or payload.get("exe"),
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


@dataclass(frozen=True)
class CorrelatedIncident:
    """Multi-event correlated security incident across heterogeneous telemetry sources."""

    tenant_id: str
    correlation_id: str
    title: str
    severity: str
    mitre_tactics: tuple[str, ...]
    matched_event_count: int
    src_ip: str | None
    evidence_summary: str


class SiemCorrelationEngine:
    """Correlates normalized SIEM events across time windows and telemetry sources."""

    def __init__(self, window_seconds: int = 900) -> None:
        self.window_seconds = window_seconds

    def correlate(self, events: Sequence[NormalizedSiemEvent]) -> list[CorrelatedIncident]:
        if not events:
            return []
        latest_ts = max(e.timestamp for e in events)
        recent = [
            e for e in events
            if abs((latest_ts - e.timestamp).total_seconds()) <= self.window_seconds
        ]
        if not recent:
            return []

        tenant_id = recent[0].tenant_id
        incidents: list[CorrelatedIncident] = []

        auth_failures = [
            e for e in recent
            if "failed password" in e.message.lower() or e.event_type == "auth_failure"
        ]
        suricata_alerts = [
            e for e in recent
            if e.source_format == "suricata_eve" and e.event_type == "suricata_alert"
        ]
        suspicious_procs = [
            e for e in recent
            if e.event_type == "process_telemetry" and e.severity.lower() in {"high", "critical"}
        ]
        fim_changes = [
            e for e in recent
            if e.event_type == "fim_change" and e.severity.lower() in {"high", "critical"}
        ]

        # 1. SSH/Auth brute-force burst (>= 5 failures from same src_ip)
        by_ip: dict[str, list[NormalizedSiemEvent]] = {}
        for ev in auth_failures:
            if ev.src_ip:
                by_ip.setdefault(ev.src_ip, []).append(ev)
        for ip, group in by_ip.items():
            if len(group) >= 5:
                incidents.append(
                    CorrelatedIncident(
                        tenant_id=tenant_id,
                        correlation_id="corr-ssh-brute-force-burst",
                        title=f"Correlated Brute-Force Burst from {ip} ({len(group)} failures)",
                        severity="high",
                        mitre_tactics=("TA0006", "T1110"),
                        matched_event_count=len(group),
                        src_ip=ip,
                        evidence_summary=f"{len(group)} authentication failures within {self.window_seconds}s",
                    )
                )

        # 2. Brute force -> suspicious execution or FIM tampering
        if auth_failures and (suspicious_procs or fim_changes):
            lead_ip = next((e.src_ip for e in auth_failures if e.src_ip), None)
            incidents.append(
                CorrelatedIncident(
                    tenant_id=tenant_id,
                    correlation_id="corr-brute-force-to-execution",
                    title="Multi-Stage Attack: Auth Failures Followed by Host Execution/Tampering",
                    severity="critical",
                    mitre_tactics=("T1110", "T1059", "T1565.001"),
                    matched_event_count=len(auth_failures) + len(suspicious_procs) + len(fim_changes),
                    src_ip=lead_ip,
                    evidence_summary=(
                        f"{len(auth_failures)} auth failure(s) correlated with "
                        f"{len(suspicious_procs)} suspicious process(es) and {len(fim_changes)} FIM change(s)"
                    ),
                )
            )

        # 3. Suricata IDS alert + suspicious process telemetry
        if suricata_alerts and suspicious_procs:
            lead_ip = next((e.src_ip for e in suricata_alerts if e.src_ip), None)
            incidents.append(
                CorrelatedIncident(
                    tenant_id=tenant_id,
                    correlation_id="corr-suricata-c2-and-suspicious-process",
                    title="Network-to-Endpoint Correlation: Suricata IDS Alert + Suspicious Process",
                    severity="critical",
                    mitre_tactics=("T1071", "T1059.004"),
                    matched_event_count=len(suricata_alerts) + len(suspicious_procs),
                    src_ip=lead_ip,
                    evidence_summary=(
                        f"{len(suricata_alerts)} Suricata alert(s) correlated with "
                        f"{len(suspicious_procs)} suspicious process execution(s)"
                    ),
                )
            )

        # 4. Suspicious process + critical FIM change (persistence)
        if suspicious_procs and fim_changes:
            incidents.append(
                CorrelatedIncident(
                    tenant_id=tenant_id,
                    correlation_id="corr-multi-stage-persistence",
                    title="Host Persistence Correlation: Suspicious Process + Critical FIM Modification",
                    severity="critical",
                    mitre_tactics=("T1059.004", "T1565.001"),
                    matched_event_count=len(suspicious_procs) + len(fim_changes),
                    src_ip=None,
                    evidence_summary=(
                        f"{len(suspicious_procs)} suspicious process(es) correlated with "
                        f"{len(fim_changes)} critical FIM modification(s)"
                    ),
                )
            )

        return incidents
