"""Opt-in automatic blocking tier with strict guardrails (default OFF)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import ipaddress
import json
from typing import Any, Literal

AutoResponseMode = Literal["off", "recommend", "auto-execute"]
DEFAULT_AUTO_RESPONSE_MODE: AutoResponseMode = "off"

AUTO_ALLOWED_ACTIONS = frozenset({"block_indicator", "isolate_endpoint"})
HUMAN_ONLY_ACTIONS = frozenset({"terminate", "delete"})

DEFAULT_PROTECTED_CIDRS = (
    "127.0.0.0/8",
    "10.0.0.0/8",
    "169.254.169.254/32",
    "1.1.1.1/32",
    "8.8.8.8/32",
)


@dataclass
class TenantAutoPolicy:
    tenant_id: str
    mode: AutoResponseMode = DEFAULT_AUTO_RESPONSE_MODE
    kill_switch_active: bool = False
    min_confidence: float = 0.85
    min_evidence_count: int = 2
    per_policy_hourly_limit: int = 10
    per_tenant_hourly_cap: int = 25
    circuit_breaker_threshold: int = 3
    default_block_ttl_seconds: int = 1800
    protected_cidrs: tuple[str, ...] = DEFAULT_PROTECTED_CIDRS
    critical_assets: set[str] = field(default_factory=set)
    dry_run: bool = False


@dataclass
class AutoExecutionRecord:
    record_id: str
    tenant_id: str
    policy_id: str
    actor: str
    action: str
    target: str
    critical_asset: bool
    confidence: float
    evidence_count: int
    status: str  # executed | recommended | dry_run | blocked | rolled_back
    expires_at: datetime | None
    confirmed_by_human: bool = False
    signature: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)


class AutoResponseTierEngine:
    """Enforces opt-in auto-response guardrails, TTL expiry, protected lists, and circuit breakers."""

    def __init__(self, signing_key: str = "phantomnet-auto-audit-key") -> None:
        self._signing_key = signing_key.encode("utf-8")
        self._policies: dict[str, TenantAutoPolicy] = {}
        self._records: list[AutoExecutionRecord] = []
        self._failures_by_tenant: dict[str, int] = {}
        self._hourly_policy_counts: dict[tuple[str, str], int] = {}
        self._hourly_tenant_counts: dict[str, int] = {}

    def get_policy(self, tenant_id: str) -> TenantAutoPolicy:
        if tenant_id not in self._policies:
            self._policies[tenant_id] = TenantAutoPolicy(tenant_id=tenant_id)
        return self._policies[tenant_id]

    def set_policy(self, policy: TenantAutoPolicy) -> None:
        self._policies[policy.tenant_id] = policy

    def trigger_kill_switch(self, tenant_id: str) -> TenantAutoPolicy:
        policy = self.get_policy(tenant_id)
        policy.kill_switch_active = True
        policy.mode = "off"
        return policy

    def is_protected_target(self, policy: TenantAutoPolicy, target: str, critical_asset: bool = False) -> bool:
        if critical_asset or target in policy.critical_assets:
            return True
        try:
            ip = ipaddress.ip_address(target)
            for cidr in policy.protected_cidrs:
                if ip in ipaddress.ip_network(cidr, strict=False):
                    return True
        except ValueError:
            pass
        return False

    def _sign_record(self, rec: AutoExecutionRecord) -> str:
        payload = json.dumps(
            {
                "record_id": rec.record_id,
                "tenant_id": rec.tenant_id,
                "actor": rec.actor,
                "action": rec.action,
                "target": rec.target,
                "status": rec.status,
            },
            sort_keys=True,
        ).encode("utf-8")
        return hmac.new(self._signing_key, payload, hashlib.sha256).hexdigest()

    def evaluate_and_act(
        self,
        *,
        tenant_id: str,
        policy_id: str,
        action: str,
        target: str,
        confidence: float,
        evidence_count: int,
        critical_asset: bool = False,
        evidence: dict[str, Any] | None = None,
        now: datetime | None = None,
    ) -> AutoExecutionRecord:
        now = now or datetime.now(timezone.utc)
        policy = self.get_policy(tenant_id)
        actor = f"policy:{policy_id}"

        def _make(status: str, expires_at: datetime | None = None) -> AutoExecutionRecord:
            rec = AutoExecutionRecord(
                record_id=f"auto-{len(self._records) + 1}",
                tenant_id=tenant_id,
                policy_id=policy_id,
                actor=actor,
                action=action,
                target=target,
                critical_asset=critical_asset,
                confidence=confidence,
                evidence_count=evidence_count,
                status=status,
                expires_at=expires_at,
                evidence=dict(evidence or {}),
            )
            rec.signature = self._sign_record(rec)
            self._records.append(rec)
            return rec

        if policy.kill_switch_active or policy.mode == "off":
            return _make("blocked")

        if action in HUMAN_ONLY_ACTIONS or action not in AUTO_ALLOWED_ACTIONS:
            return _make("recommended")

        if action == "isolate_endpoint" and critical_asset:
            return _make("recommended")

        if self.is_protected_target(policy, target, critical_asset=critical_asset):
            return _make("blocked")

        if confidence < policy.min_confidence or evidence_count < policy.min_evidence_count:
            return _make("recommended")

        if self._hourly_policy_counts.get((tenant_id, policy_id), 0) >= policy.per_policy_hourly_limit:
            return _make("blocked")

        if self._hourly_tenant_counts.get(tenant_id, 0) >= policy.per_tenant_hourly_cap:
            return _make("blocked")

        if policy.mode == "recommend":
            return _make("recommended")

        if policy.dry_run:
            return _make("dry_run")

        self._hourly_policy_counts[(tenant_id, policy_id)] = (
            self._hourly_policy_counts.get((tenant_id, policy_id), 0) + 1
        )
        self._hourly_tenant_counts[tenant_id] = self._hourly_tenant_counts.get(tenant_id, 0) + 1
        expires_at = now + timedelta(seconds=policy.default_block_ttl_seconds)
        return _make("executed", expires_at=expires_at)

    def record_failure_or_rollback(self, tenant_id: str) -> bool:
        """Increment failure counter; trips circuit breaker (disables auto mode) at threshold."""
        policy = self.get_policy(tenant_id)
        count = self._failures_by_tenant.get(tenant_id, 0) + 1
        self._failures_by_tenant[tenant_id] = count
        if count >= policy.circuit_breaker_threshold:
            policy.mode = "off"
            return True
        return False

    def expire_ttl_blocks(self, now: datetime | None = None) -> list[AutoExecutionRecord]:
        now = now or datetime.now(timezone.utc)
        reversed_records: list[AutoExecutionRecord] = []
        for rec in self._records:
            if (
                rec.status == "executed"
                and not rec.confirmed_by_human
                and rec.expires_at is not None
                and rec.expires_at <= now
            ):
                rec.status = "rolled_back"
                reversed_records.append(rec)
        return reversed_records

    @staticmethod
    def can_policy_approve(requester_actor: str, approver_actor: str) -> bool:
        """Separation of duties: policy-created requests cannot be approved by any policy actor."""
        if approver_actor.startswith("policy:") or requester_actor == approver_actor:
            return False
        return True

    def dry_run_comparison_report(
        self, analyst_decisions: dict[str, str]
    ) -> dict[str, Any]:
        dry_runs = [r for r in self._records if r.status == "dry_run"]
        matched = sum(1 for r in dry_runs if analyst_decisions.get(r.target) == r.action)
        return {
            "dry_run_count": len(dry_runs),
            "matched_analyst_decisions": matched,
        }
