"""Phase AM: Unified Multi-Agent Orchestration Contract, Shared Context & QA Gate.

Reuses PhantomNet's existing `multi_agent.py`, `investigation.py`, and
`ExecutionEventRepository` — zero duplicate agent registries and zero new
database migrations.

Enforces:
  - Structured, trace-propagated handoffs between permitted agent roles.
  - Shared investigation context preserving facts vs hypotheses without overwriting.
  - Explicit Quality Assurance gate that rejects incomplete/unsupported work and
    NEVER bypasses human approval or approves its own restricted actions.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.runtime.multi_agent import send_agent_message


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class SharedInvestigationContext:
    investigation_id: str
    parent_task_id: str
    tenant_id: str
    scenario_id: str
    trace_id: str
    evidence_refs: list[str] = field(default_factory=list)
    verified_facts: list[dict[str, Any]] = field(default_factory=list)
    unverified_hypotheses: list[dict[str, Any]] = field(default_factory=list)
    contradictions: list[dict[str, Any]] = field(default_factory=list)
    agent_ownership: list[str] = field(default_factory=list)
    handoffs: list[dict[str, Any]] = field(default_factory=list)
    failed_stages: list[str] = field(default_factory=list)
    decision_state: str = "pending"
    approval_state: str = "awaiting_approval"
    recovery_state: str = "draft"
    can_self_approve: bool = False
    enforcement_executed: bool = False

    def add_owner(self, role_key: str) -> None:
        rk = (role_key or "").strip().lower()
        if rk and rk not in self.agent_ownership:
            self.agent_ownership.append(rk)

    def to_summary(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "fact_count": len(self.verified_facts),
            "hypothesis_count": len(self.unverified_hypotheses),
            "contradiction_count": len(self.contradictions),
            "handoff_count": len(self.handoffs),
        }


async def record_structured_handoff(
    db: AsyncSession,
    *,
    ctx: SharedInvestigationContext,
    from_role: str,
    to_role: str,
    handoff_reason: str,
    input_refs: list[str] | None = None,
    output_refs: list[str] | None = None,
    hop_count: int = 1,
    status: str = "completed",
) -> dict[str, Any]:
    """Persist a structured handoff using existing `multi_agent.send_agent_message`."""
    ctx.add_owner(from_role)
    ctx.add_owner(to_role)
    payload = {
        "investigation_id": ctx.investigation_id,
        "scenario_id": ctx.scenario_id,
        "handoff_reason": (handoff_reason or "stage_transition").strip()[:240],
        "input_refs": list(input_refs or []),
        "output_refs": list(output_refs or []),
        "status": status,
        "timestamp": _utc_iso(),
    }
    msg = await send_agent_message(
        db,
        tenant_id=UUID(ctx.tenant_id),
        task_id=UUID(ctx.parent_task_id),
        sender_role=from_role,
        recipient_role=to_role,
        message_type="handoff",
        payload=payload,
        provenance="orchestration_contract",
        hop_count=hop_count,
    )
    record = {
        "message_id": msg["message_id"],
        "from_role": from_role,
        "to_role": to_role,
        "reason": payload["handoff_reason"],
        "input_refs": payload["input_refs"],
        "output_refs": payload["output_refs"],
        "status": status,
        "trace_id": msg["trace_id"],
        "timestamp": payload["timestamp"],
    }
    ctx.handoffs.append(record)
    return record


def evaluate_qa_gate(
    *,
    ctx: SharedInvestigationContext,
    reasoning_metrics: dict[str, Any],
    required_completeness: float = 1.0,
) -> dict[str, Any]:
    """Evaluate investigation readiness strictly without ever bypassing human approval."""
    rejection_reasons: list[str] = []

    if ctx.failed_stages:
        rejection_reasons.append(f"mandatory_stage_failed:{','.join(ctx.failed_stages)}")
    if float(reasoning_metrics.get("investigation_completeness", 0.0)) < required_completeness:
        rejection_reasons.append("incomplete_investigation_stages")
    if int(reasoning_metrics.get("unsupported_conclusions", 0)) > 0:
        rejection_reasons.append("unsupported_hypothesis_without_evidence")
    if float(reasoning_metrics.get("evidence_accuracy", 0.0)) < 1.0:
        rejection_reasons.append("fact_missing_evidence_reference")

    if rejection_reasons:
        verdict = "reject"
    elif ctx.contradictions:
        verdict = "escalate"
    else:
        verdict = "pass"

    return {
        "verdict": verdict,
        "rejection_reasons": rejection_reasons,
        "contradictions_present": bool(ctx.contradictions),
        "requires_human_approval": True,
        "can_self_approve": False,
        "enforcement_executed": False,
        "evaluated_at": _utc_iso(),
    }
