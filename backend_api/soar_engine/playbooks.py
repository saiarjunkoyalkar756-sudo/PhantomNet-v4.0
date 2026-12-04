"""Declarative SOAR playbooks and SSRF-guarded external ticketing/case connectors."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from typing import Any
import uuid


@dataclass(frozen=True)
class SoarPlaybook:
    """Approval-bound SOAR playbook definition."""

    playbook_id: str
    name: str
    description: str
    recommended_action: str  # block_ip | isolate_endpoint | disable_account
    trigger_rule_ids: tuple[str, ...] = field(default_factory=tuple)
    trigger_correlation_ids: tuple[str, ...] = field(default_factory=tuple)
    requires_human_approval: bool = True
    steps: tuple[str, ...] = (
        "enrich_threat_intel",
        "create_governed_remediation_request",
        "dispatch_soc_ticket",
        "anchor_audit_record",
    )


DEFAULT_SOAR_PLAYBOOKS: dict[str, SoarPlaybook] = {
    "pb-c2-beacon-containment": SoarPlaybook(
        playbook_id="pb-c2-beacon-containment",
        name="C2 Beacon & Suricata Alert Containment",
        description="Enriches C2 IP/JA3 IOCs, queues approval-bound IP block, and notifies SOC ticketing.",
        recommended_action="block_ip",
        trigger_rule_ids=("sigma-suricata-ids-alert",),
        trigger_correlation_ids=("corr-suricata-c2-and-suspicious-process",),
    ),
    "pb-ransomware-fim-isolation": SoarPlaybook(
        playbook_id="pb-ransomware-fim-isolation",
        name="Critical FIM & Persistence Host Isolation",
        description="Queues approval-bound host isolation when critical system files are tampered with.",
        recommended_action="isolate_endpoint",
        trigger_rule_ids=("sigma-linux-fim-critical-change",),
        trigger_correlation_ids=("corr-multi-stage-persistence", "corr-brute-force-to-execution"),
    ),
    "pb-brute-force-lockout": SoarPlaybook(
        playbook_id="pb-brute-force-lockout",
        name="Brute-Force Source IP Containment",
        description="Queues approval-bound IP block on correlated SSH or Windows logon brute-force bursts.",
        recommended_action="block_ip",
        trigger_rule_ids=("sigma-windows-failed-logon",),
        trigger_correlation_ids=("corr-ssh-brute-force-burst",),
    ),
    "pb-windows-persistence-triage": SoarPlaybook(
        playbook_id="pb-windows-persistence-triage",
        name="Windows Service Persistence Triage",
        description="Queues approval-bound endpoint isolation and creates a SOC investigation ticket for Event ID 7045.",
        recommended_action="isolate_endpoint",
        trigger_rule_ids=("sigma-windows-service-installed",),
    ),
}


def build_soar_ticket_payload(
    *,
    tenant_id: str,
    playbook: SoarPlaybook,
    target: str,
    provider: str,
    evidence: dict[str, Any],
    remediation_action_id: str,
) -> dict[str, Any]:
    """Build a standardized SOAR ticket/webhook payload for Jira, ServiceNow, PagerDuty, or Slack."""
    execution_id = f"soar-{uuid.uuid4().hex[:12]}"
    created_at = datetime.now(timezone.utc).isoformat()
    body = {
        "execution_id": execution_id,
        "tenant_id": tenant_id,
        "provider": provider,
        "playbook_id": playbook.playbook_id,
        "playbook_name": playbook.name,
        "recommended_action": playbook.recommended_action,
        "requires_human_approval": playbook.requires_human_approval,
        "remediation_action_id": remediation_action_id,
        "target": target,
        "evidence": evidence,
        "created_at": created_at,
    }
    digest = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    body["payload_sha256"] = digest
    return body
