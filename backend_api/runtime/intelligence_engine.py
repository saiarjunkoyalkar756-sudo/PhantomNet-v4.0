"""Phase AL: Unified Autonomous Intelligence Engine (Simulation-Only).

Connects existing PhantomNet subsystems into a single, state-driven,
evidence-grounded intelligence lifecycle with ZERO duplicate storage systems
and ZERO new database migrations:

  synthetic_event -> analysis -> evidence -> investigation ->
  hypothesis_evaluation -> multi_agent_coordination -> policy_decision ->
  awaiting_human_approval (NO self-approval) -> recovery_planning ->
  continuous_learning -> evaluation

Every output strictly preserves `is_synthetic=True`, `is_simulated=True`,
`enforcement_executed=False`, and `can_self_approve=False`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.governance.evaluation import run_and_persist_evaluation
from backend_api.governance.scenario_service import BUILTIN_SCENARIOS, run_scenario_proposal
from backend_api.runtime.autonomous_dispatch import dispatch_delegation_batch
from backend_api.runtime.investigation import (
    add_investigation_entry,
    create_investigation,
    get_investigation,
    transition_investigation_status,
)
from backend_api.runtime.knowledge_service import (
    detect_knowledge_conflicts,
    record_investigation_lesson,
    retrieve_knowledge_for_investigation,
)
from backend_api.runtime.multi_agent import send_agent_message
from backend_api.runtime.observability import ensure_trace_id, scrub_trace_payload
from backend_api.runtime.orchestration_contract import (
    SharedInvestigationContext,
    evaluate_qa_gate,
    record_structured_handoff,
)
from backend_api.runtime.recovery_service import create_recovery_plan
from backend_api.shared.database import TaskSessionRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository

REQUIRED_STAGES: tuple[str, ...] = (
    "synthetic_scenario",
    "investigation_created",
    "knowledge_retrieved",
    "agents_coordinated",
    "facts_and_hypotheses",
    "policy_gate",
    "recovery_plan_drafted",
    "evaluation_recorded",
)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def evaluate_reasoning_quality(
    *,
    facts: list[dict[str, Any]],
    hypotheses: list[dict[str, Any]],
    completed_stages: list[str],
    conflicts: list[dict[str, Any]],
    expected_review_required: bool,
    recommended_review: bool,
) -> dict[str, Any]:
    """Compute reproducible deterministic reasoning metrics against synthetic ground truth."""
    facts_with_ev = sum(1 for f in facts if f.get("evidence_refs"))
    evidence_accuracy = round(facts_with_ev / len(facts), 4) if facts else 0.0
    unsupported_conclusions = sum(1 for h in hypotheses if not h.get("evidence_refs"))
    completeness = round(
        len(set(completed_stages) & set(REQUIRED_STAGES)) / len(REQUIRED_STAGES),
        4,
    )
    false_positive = (not expected_review_required) and recommended_review
    return {
        "evidence_accuracy": evidence_accuracy,
        "investigation_completeness": completeness,
        "unsupported_conclusions": unsupported_conclusions,
        "contradictions_detected": len(conflicts),
        "false_positive": bool(false_positive),
        "expected_review_required": bool(expected_review_required),
        "recommended_review": bool(recommended_review),
        "is_synthetic": True,
        "is_simulated": True,
        "enforcement_executed": False,
    }


async def run_autonomous_intelligence_cycle(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    scenario_key: str | None = None,
    query: str = "synthetic",
    actor: str = "intelligence_engine",
    expected_review_required: bool = True,
    include_unsupported_hypothesis: bool = False,
) -> dict[str, Any]:
    """Execute one complete, auditable, simulation-only intelligence cycle.

    Deliberately halts at `awaiting_human_approval` so autonomous agents can
    NEVER self-approve restricted actions or execute live enforcement.
    """
    resolved_key = scenario_key if scenario_key in BUILTIN_SCENARIOS else next(iter(BUILTIN_SCENARIOS.keys()))
    trace_id = ensure_trace_id()
    stages: list[str] = []
    missing_evidence: list[str] = []

    # 1. Synthetic scenario proposal
    scenario = await run_scenario_proposal(
        db,
        tenant_id=tenant_id,
        scenario_key=resolved_key,
        actor=actor,
    )
    stages.append("synthetic_scenario")
    ev_refs = list(scenario.get("evidence_refs") or [f"syn-ev-{resolved_key}"])

    # 2. Root orchestration task
    root_task_id = uuid4()
    root_task = TaskSessionRow(
        id=root_task_id,
        tenant_id=tenant_id,
        title=f"Autonomous intelligence cycle: {resolved_key}",
        priority="high",
        status="running",
        agent_key="orchestrator",
        summary="Simulation-only multi-agent intelligence run.",
        checkpoint={
            "trace_id": trace_id,
            "budget": {"max_tokens": 8000, "max_duration_sec": 300},
            "scenario_id": scenario["scenario_id"],
            "is_synthetic": True,
            "enforcement_executed": False,
        },
    )
    db.add(root_task)
    await db.flush()

    # 3. Structured investigation
    inv = await create_investigation(
        db,
        tenant_id=tenant_id,
        title=f"Synthetic Analysis — {resolved_key}",
        summary=f"Evidence-grounded synthetic intelligence run for scenario '{resolved_key}'.",
        severity="high" if expected_review_required else "low",
        trace_id=trace_id,
        scenario_id=scenario["scenario_id"],
        task_id=str(root_task_id),
        evidence_refs=ev_refs,
        actor=actor,
    )
    inv_id = inv["investigation_id"]
    stages.append("investigation_created")

    # 4. Knowledge retrieval & contradiction check
    knowledge_ctx = await retrieve_knowledge_for_investigation(
        db,
        tenant_id=tenant_id,
        investigation_id=inv_id,
        query=query,
        role_key="investigation",
        limit=10,
    )
    conflicts = await detect_knowledge_conflicts(db, tenant_id=tenant_id)
    stages.append("knowledge_retrieved")

    # 5. Controlled multi-agent delegation + structured handoff
    dispatch = await dispatch_delegation_batch(
        db,
        tenant_id=tenant_id,
        parent_task_id=root_task_id,
        from_role="orchestrator",
        assignments=[
            {"to_role": "investigation", "goal": f"Correlate synthetic evidence for {resolved_key}"},
            {"to_role": "evidence", "goal": f"Verify provenance for {resolved_key}"},
            {"to_role": "quality_assurance", "goal": f"Check unsupported claims for {resolved_key}"},
        ],
        actor=actor,
    )
    await send_agent_message(
        db,
        tenant_id=tenant_id,
        task_id=root_task_id,
        sender_role="investigation",
        recipient_role="quality_assurance",
        message_type="handoff",
        payload={
            "investigation_id": inv_id,
            "evidence_count": len(ev_refs),
            "conflicts_detected": len(conflicts),
        },
        provenance="intelligence_engine",
        hop_count=1,
    )
    stages.append("agents_coordinated")

    # 6. Evidence-grounded facts vs hypotheses separation
    await add_investigation_entry(
        db,
        tenant_id=tenant_id,
        investigation_id=inv_id,
        kind="verified_fact",
        statement=f"Deterministic synthetic scenario '{resolved_key}' generated {len(ev_refs)} evidence reference(s).",
        confidence=1.0,
        evidence_refs=ev_refs,
        provenance="synthetic_scenario_engine",
        actor="evidence",
    )
    hyp_refs = [] if include_unsupported_hypothesis else ev_refs
    if not hyp_refs:
        missing_evidence.append("hypothesis_missing_evidence_ref")
    await add_investigation_entry(
        db,
        tenant_id=tenant_id,
        investigation_id=inv_id,
        kind="ai_hypothesis",
        statement=f"Scenario '{resolved_key}' warrants human review to distinguish anomaly from scheduled batch activity.",
        confidence=0.68,
        uncertainty="Synthetic baseline lacks historical seasonality window.",
        evidence_refs=hyp_refs,
        provenance="investigation_agent",
        actor="investigation",
    )
    stages.append("facts_and_hypotheses")

    # 7. Policy boundary: ALWAYS halt at awaiting_approval (never self-approve)
    await transition_investigation_status(
        db,
        tenant_id=tenant_id,
        investigation_id=inv_id,
        new_status="awaiting_approval",
        comment="Halted at human approval gate; agents cannot self-approve.",
        actor="policy_evaluation",
    )
    stages.append("policy_gate")

    # 8. Draft simulation-only recovery plan
    recovery = await create_recovery_plan(
        db,
        tenant_id=tenant_id,
        title=f"Simulated recovery plan — {resolved_key}",
        scenario_key="worker_crash",
        priority="medium",
        actor=actor,
    )
    stages.append("recovery_plan_drafted")

    # 9. Continuous learning lesson linked to investigation
    lesson = await record_investigation_lesson(
        db,
        tenant_id=tenant_id,
        investigation_id=inv_id,
        title=f"Baseline note for {resolved_key}",
        content="Retained synthetic evidence linkage and contradiction check before escalating to human review.",
        evidence_refs=ev_refs,
        trace_id=trace_id,
        actor=actor,
    )

    # 10. Ground-truth evaluation & laboratory metrics
    eval_run = await run_and_persist_evaluation(db, tenant_id=tenant_id, actor=actor)
    stages.append("evaluation_recorded")

    detail = await get_investigation(db, tenant_id=tenant_id, investigation_id=inv_id, include_timeline=True)
    ctx = SharedInvestigationContext(
        investigation_id=inv_id,
        parent_task_id=str(root_task_id),
        tenant_id=str(tenant_id),
        scenario_id=scenario["scenario_id"],
        trace_id=trace_id,
        evidence_refs=ev_refs,
        verified_facts=list(detail["verified_facts"]),
        unverified_hypotheses=list(detail["ai_hypotheses"]),
        contradictions=conflicts,
        agent_ownership=["orchestrator", "investigation", "evidence", "quality_assurance", "policy_evaluation"],
        decision_state="evaluated",
        approval_state="awaiting_approval",
        recovery_state=recovery["status"],
    )
    await record_structured_handoff(
        db,
        ctx=ctx,
        from_role="evidence",
        to_role="quality_assurance",
        handoff_reason="verify_fact_hypothesis_separation",
        input_refs=ev_refs,
        output_refs=[inv_id],
        hop_count=2,
    )
    await record_structured_handoff(
        db,
        ctx=ctx,
        from_role="quality_assurance",
        to_role="policy_evaluation",
        handoff_reason="escalate_to_human_approval_gate",
        input_refs=[inv_id],
        output_refs=[recovery["plan_id"]],
        hop_count=3,
    )

    reasoning_metrics = evaluate_reasoning_quality(
        facts=detail["verified_facts"],
        hypotheses=detail["ai_hypotheses"],
        completed_stages=stages,
        conflicts=conflicts,
        expected_review_required=expected_review_required,
        recommended_review=True,
    )
    qa_result = evaluate_qa_gate(ctx=ctx, reasoning_metrics=reasoning_metrics)

    await ExecutionEventRepository().append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.cycle_completed",
        message=f"Completed simulation intelligence cycle for {inv_id} (qa={qa_result['verdict']}, awaiting human approval)",
        task_id=root_task_id,
        payload=scrub_trace_payload(
            {
                "investigation_id": inv_id,
                "trace_id": trace_id,
                "stages_completed": len(stages),
                "unsupported_conclusions": reasoning_metrics["unsupported_conclusions"],
                "qa_verdict": qa_result["verdict"],
                "handoff_count": len(ctx.handoffs),
                "enforcement_executed": False,
                "can_self_approve": False,
            }
        ),
    )
    await db.flush()

    return {
        "investigation_id": inv_id,
        "root_task_id": str(root_task_id),
        "scenario_id": scenario["scenario_id"],
        "scenario_key": resolved_key,
        "trace_id": trace_id,
        "status": "awaiting_approval",
        "can_self_approve": False,
        "is_synthetic": True,
        "is_simulated": True,
        "enforcement_executed": False,
        "stages_completed": stages,
        "missing_evidence": missing_evidence,
        "dispatched_count": dispatch["dispatched_count"],
        "handoff_count": len(ctx.handoffs),
        "qa_gate": qa_result,
        "shared_context": ctx.to_summary(),
        "knowledge_related_count": len(knowledge_ctx["related"]),
        "contradictions_detected": len(conflicts),
        "recovery_plan_id": recovery["plan_id"],
        "lesson_knowledge_id": lesson["knowledge_id"],
        "evaluation_id": eval_run.get("evaluation_id") or eval_run.get("run_id") or eval_run.get("id"),
        "reasoning_metrics": reasoning_metrics,
        "completed_at": _utc_iso(),
    }
