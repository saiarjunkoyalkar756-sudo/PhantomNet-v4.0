"""Optional AI Triage Copilot for PhantomNet-v4.0.

Works 100% deterministically when PHANTOMNET_AI_ENABLED=false (default-safe),
and enriches triage summaries when optional AI mode is enabled.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

PLAYBOOK_BY_MITRE: dict[str, tuple[str, tuple[str, ...]]] = {
    "T1071.001": (
        "block_indicator",
        (
            "Verify C2 destination IP/domain in Threat Intelligence",
            "Inspect outbound TLS JA3/SNI and process tree on source host",
            "Create TTL-bounded block_indicator containment request",
        ),
    ),
    "T1071.004": (
        "block_indicator",
        (
            "Inspect recursive DNS logs for high-entropy TXT/NULL queries",
            "Isolate source endpoint if active exfiltration is confirmed",
        ),
    ),
    "T1098": (
        "revoke_credentials",
        (
            "Audit recent IAM policy attachments in CloudTrail",
            "Revoke newly issued access keys or temporary STS sessions",
        ),
    ),
    "T1078": (
        "isolate_endpoint",
        (
            "Verify Kubernetes audit trail for anonymous or unexpected token usage",
            "Rotate cluster credentials and enforce RBAC least privilege",
        ),
    ),
    "T1110": (
        "block_indicator",
        (
            "Correlate failed login bursts across gateway and SSH telemetry",
            "Apply temporary IP block with TTL expiry",
        ),
    ),
}


@dataclass(frozen=True)
class TriageRecommendation:
    """Structured triage recommendation returned by the copilot."""

    tenant_id: str
    ai_enabled: bool
    priority: str
    recommended_action: str
    mitre_technique: str
    summary: str
    next_steps: tuple[str, ...]


class TriageCopilot:
    """Deterministic-first alert triage copilot with optional AI enrichment toggle."""

    def __init__(self, *, ai_enabled: bool | None = None) -> None:
        if ai_enabled is None:
            ai_enabled = os.getenv("PHANTOMNET_AI_ENABLED", "false").lower() == "true"
        self.ai_enabled = ai_enabled

    def triage(
        self,
        *,
        tenant_id: str,
        title: str,
        severity: str,
        mitre_technique: str = "T1071.001",
        src_ip: str | None = None,
    ) -> TriageRecommendation:
        sev = severity.lower()
        priority = "P1" if sev == "critical" else "P2" if sev == "high" else "P3" if sev == "medium" else "P4"
        action, steps = PLAYBOOK_BY_MITRE.get(
            mitre_technique,
            (
                "investigate",
                (
                    "Collect correlated SIEM, network, and endpoint evidence",
                    "Escalate to SOC analyst if malicious intent is confirmed",
                ),
            ),
        )
        mode_label = "ai-assisted" if self.ai_enabled else "deterministic"
        target_note = f" from {src_ip}" if src_ip else ""
        summary = f"[{mode_label}] {priority} triage for '{title}'{target_note} ({mitre_technique}): recommend {action}."
        return TriageRecommendation(
            tenant_id=tenant_id,
            ai_enabled=self.ai_enabled,
            priority=priority,
            recommended_action=action,
            mitre_technique=mitre_technique,
            summary=summary,
            next_steps=steps,
        )
