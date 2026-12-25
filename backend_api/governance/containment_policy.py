"""Deterministic containment policy & safety guardrail engine (proposal-only).

Evaluates whether a *proposed* defensive action satisfies hard safety rules
before a human operator can approve it:
  - Protected target denylist (loopback, link-local, metadata, critical services, operator allowlist)
  - Kill switch enforcement
  - HMAC audit-signing readiness check
  - Mandatory bounded TTL and explicit rollback criteria
  - Mandatory human approval (`can_self_approve=False`)

Never executes live firewall/endpoint changes (`enforcement_executed=False`).
"""

from __future__ import annotations

import ipaddress
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from backend_api.shared.audit_signing import get_audit_hmac_status, sign_audit_payload

DEFAULT_PROTECTED_SERVICES: frozenset[str] = frozenset(
    {"svc-auth", "svc-dns", "svc-gateway", "localhost", "127.0.0.1", "::1"}
)

MIN_TTL_SECONDS = 60
MAX_TTL_SECONDS = 3600


@dataclass(frozen=True)
class PolicyEvaluationResult:
    target: str
    action_type: str
    allowed_for_human_review: bool
    blocked_reasons: list[str]
    requires_human_approval: bool
    can_self_approve: bool
    ttl_seconds: int
    rollback_criteria: str
    hmac_audit_status: str
    audit_signature: str | None
    enforcement_enabled: bool = False
    enforcement_executed: bool = False
    is_simulated: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _is_protected_ip(target: str) -> bool:
    try:
        ip = ipaddress.ip_address(target)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast


def evaluate_containment_proposal(
    *,
    target: str,
    action_type: str,
    confidence: float,
    evidence_refs: list[str],
    ttl_seconds: int = 300,
    kill_switch_active: bool = False,
    protected_assets: set[str] | frozenset[str] | None = None,
    require_hmac_ready: bool = True,
) -> PolicyEvaluationResult:
    """Validate a proposed defensive action against hard deterministic safety guardrails."""
    cleaned_target = (target or "").strip()
    blocked: list[str] = []

    if kill_switch_active:
        blocked.append("kill_switch_active")
    if not cleaned_target:
        blocked.append("missing_target")
    if not evidence_refs:
        blocked.append("missing_supporting_evidence")

    protected = set(DEFAULT_PROTECTED_SERVICES) | {a.strip().lower() for a in (protected_assets or set())}
    if cleaned_target.lower() in protected or _is_protected_ip(cleaned_target):
        blocked.append("protected_asset_or_reserved_ip")

    hmac_status = get_audit_hmac_status()
    if require_hmac_ready and not hmac_status["configured"]:
        blocked.append("hmac_audit_signing_not_configured")

    clamped_ttl = max(MIN_TTL_SECONDS, min(MAX_TTL_SECONDS, int(ttl_seconds)))
    rollback = (
        f"Automatically expire simulated rule for '{cleaned_target}' after {clamped_ttl}s "
        "or immediately on operator rollback / kill-switch activation."
    )

    sig: str | None = None
    if hmac_status["configured"]:
        sig = sign_audit_payload(
            {
                "target": cleaned_target,
                "action_type": action_type,
                "confidence": round(float(confidence), 4),
                "evidence_refs": list(evidence_refs),
                "ttl_seconds": clamped_ttl,
                "timestamp": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                "is_simulated": True,
                "enforcement_executed": False,
            }
        )

    return PolicyEvaluationResult(
        target=cleaned_target,
        action_type=action_type,
        allowed_for_human_review=len(blocked) == 0,
        blocked_reasons=blocked,
        requires_human_approval=True,
        can_self_approve=False,
        ttl_seconds=clamped_ttl,
        rollback_criteria=rollback,
        hmac_audit_status=hmac_status["status"],
        audit_signature=sig,
        enforcement_enabled=False,
        enforcement_executed=False,
        is_simulated=True,
    )
