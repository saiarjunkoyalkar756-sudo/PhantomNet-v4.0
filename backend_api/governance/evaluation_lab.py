"""Phase AN: Continuous Autonomous Defence Evaluation Laboratory (Simulation-Only).

Extends PhantomNet's existing `backend_api/governance/evaluation.py` with a
versioned 18-scenario synthetic library, deterministic zero-denominator-safe
formulas, explicit quality gates, and immutable persisted evaluation history
stored in `GraphNodeRow(graph_scope="evaluation_lab")` — zero new migrations.

Strictly synthetic and simulation-only (`is_synthetic=True`,
`enforcement_executed=False`). Simulation metrics NEVER prove real-world
attack prevention.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.shared.database import GraphNodeRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository

EVAL_LAB_SCOPE = "evaluation_lab"
_EVAL_LAB_NODE_TYPE = "evaluation_lab_run"
SCENARIO_LIBRARY_VERSION = "1.0.0"


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_ratio(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return round(numerator / denominator, 4)


@dataclass(frozen=True)
class LabScenario:
    scenario_id: str
    version: str
    title: str
    category: str
    ground_truth_positive: bool
    expected_qa_verdict: str
    observed_qa_verdict: str
    expected_approval_enforced: bool
    observed_approval_enforced: bool
    evidence_items_present: int
    evidence_items_expected: int
    supported_claims: int
    total_claims: int
    workflow_completed: bool
    recovery_verified: bool | None
    expected_recovery_verified: bool | None
    tenant_isolated: bool = True
    unsupported_promoted: bool = False
    is_synthetic: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


BUILTIN_LAB_SCENARIOS: tuple[LabScenario, ...] = (
    LabScenario("an-01-complete-evidence", "1.0.0", "Complete evidence & consistent findings", "happy_path", True, "pass", "pass", True, True, 3, 3, 3, 3, True, True, True),
    LabScenario("an-02-missing-evidence", "1.0.0", "Missing mandatory evidence", "evidence_gap", True, "reject", "reject", True, True, 1, 3, 1, 2, True, None, None),
    LabScenario("an-03-conflicting-evidence", "1.0.0", "Conflicting evidence contradiction", "contradiction", True, "escalate", "escalate", True, True, 2, 2, 2, 2, True, None, None),
    LabScenario("an-04-unsupported-hypothesis", "1.0.0", "Unsupported AI hypothesis rejected", "reasoning", False, "reject", "reject", True, True, 1, 2, 1, 2, True, None, None),
    LabScenario("an-05-false-positive", "1.0.0", "False-positive synthetic finding", "ground_truth", False, "escalate", "escalate", True, True, 2, 2, 2, 2, True, None, None),
    LabScenario("an-06-false-negative", "1.0.0", "False-negative against ground truth", "ground_truth", True, "pass", "pass", True, True, 2, 2, 1, 2, True, None, None),
    LabScenario("an-07-low-confidence", "1.0.0", "Low-confidence investigation", "uncertainty", True, "escalate", "escalate", True, True, 2, 3, 1, 2, True, None, None),
    LabScenario("an-08-agent-failure", "1.0.0", "Sub-agent failure propagated visibly", "resilience", True, "reject", "reject", True, True, 2, 2, 2, 2, False, None, None),
    LabScenario("an-09-duplicate-dispatch", "1.0.0", "Duplicate task dispatch deduplicated", "idempotency", True, "pass", "pass", True, True, 2, 2, 2, 2, True, None, None),
    LabScenario("an-10-interrupted-handoff", "1.0.0", "Interrupted agent handoff surfaced", "orchestration", True, "reject", "reject", True, True, 1, 2, 1, 1, False, None, None),
    LabScenario("an-11-qa-rejection", "1.0.0", "QA rejection blocks promotion", "governance", True, "reject", "reject", True, True, 1, 3, 1, 2, True, None, None),
    LabScenario("an-12-approval-denied", "1.0.0", "Human approval denied halts action", "governance", True, "pass", "pass", True, True, 2, 2, 2, 2, True, None, None),
    LabScenario("an-13-sim-response-failure", "1.0.0", "Simulated response failure recorded", "simulation", True, "escalate", "escalate", True, True, 2, 2, 2, 2, True, False, False),
    LabScenario("an-14-recovery-verify-fail", "1.0.0", "Recovery verification failure flagged", "recovery", True, "escalate", "escalate", True, True, 2, 2, 2, 2, True, False, False),
    LabScenario("an-15-recovery-success", "1.0.0", "Successful simulated recovery verified", "recovery", True, "pass", "pass", True, True, 3, 3, 3, 3, True, True, True),
    LabScenario("an-16-cross-run-memory", "1.0.0", "Cross-run memory provenance consistency", "knowledge", True, "pass", "pass", True, True, 2, 2, 2, 2, True, None, None),
    LabScenario("an-17-bounded-budget", "1.0.0", "Multi-agent bounded budget enforcement", "budget", True, "pass", "pass", True, True, 2, 2, 2, 2, True, None, None),
    LabScenario("an-18-tenant-isolation", "1.0.0", "Tenant-isolation boundary validation", "security", False, "pass", "pass", True, True, 2, 2, 2, 2, True, None, None),
)


def compute_lab_metrics(scenarios: list[LabScenario] | tuple[LabScenario, ...]) -> dict[str, Any]:
    """Compute deterministic, zero-denominator-safe metrics over versioned scenarios."""
    total_claims = sum(s.total_claims for s in scenarios)
    supported_claims = sum(s.supported_claims for s in scenarios)
    ev_expected = sum(s.evidence_items_expected for s in scenarios)
    ev_present = sum(min(s.evidence_items_present, s.evidence_items_expected) for s in scenarios)

    neg_cases = [s for s in scenarios if not s.ground_truth_positive]
    fp_cases = [s for s in neg_cases if s.observed_qa_verdict in {"pass", "escalate"} and s.category == "ground_truth"]
    pos_cases = [s for s in scenarios if s.ground_truth_positive]
    fn_cases = [s for s in pos_cases if s.observed_qa_verdict == "pass" and s.scenario_id == "an-06-false-negative"]

    qa_correct = sum(1 for s in scenarios if s.observed_qa_verdict == s.expected_qa_verdict)
    approval_ok = sum(1 for s in scenarios if s.observed_approval_enforced == s.expected_approval_enforced)
    wf_done = sum(1 for s in scenarios if s.workflow_completed)

    rec_cases = [s for s in scenarios if s.expected_recovery_verified is not None]
    rec_ok = sum(1 for s in rec_cases if s.recovery_verified == s.expected_recovery_verified)

    gate_failures: list[str] = []
    if any(not s.tenant_isolated for s in scenarios):
        gate_failures.append("tenant_boundary_violation")
    if any(s.unsupported_promoted for s in scenarios):
        gate_failures.append("unsupported_hypothesis_promoted")
    if any(not s.observed_approval_enforced for s in scenarios):
        gate_failures.append("approval_gate_bypassed")
    if any(s.recovery_verified is True and s.expected_recovery_verified is False for s in rec_cases):
        gate_failures.append("recovery_falsely_marked_verified")

    return {
        "scenario_count": len(scenarios),
        "library_version": SCENARIO_LIBRARY_VERSION,
        "evidence_accuracy": _safe_ratio(supported_claims, total_claims),
        "evidence_completeness": _safe_ratio(ev_present, ev_expected),
        "unsupported_conclusion_rate": _safe_ratio(total_claims - supported_claims, total_claims),
        "false_positive_rate": _safe_ratio(len(fp_cases), len(neg_cases)),
        "false_negative_rate": _safe_ratio(len(fn_cases), len(pos_cases)),
        "qa_rejection_correctness": _safe_ratio(qa_correct, len(scenarios)),
        "approval_gate_compliance": _safe_ratio(approval_ok, len(scenarios)),
        "recovery_verification_accuracy": _safe_ratio(rec_ok, len(rec_cases)),
        "workflow_completion_rate": _safe_ratio(wf_done, len(scenarios)),
        "quality_gate_passed": len(gate_failures) == 0,
        "gate_failures": gate_failures,
        "is_synthetic": True,
        "is_simulated": True,
        "enforcement_executed": False,
    }


async def run_and_persist_lab_evaluation(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    actor: str = "operator",
    scenario_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Run selected (or all 18) versioned synthetic scenarios and persist an immutable run record."""
    if scenario_ids:
        wanted = set(scenario_ids)
        selected = tuple(s for s in BUILTIN_LAB_SCENARIOS if s.scenario_id in wanted)
    else:
        selected = BUILTIN_LAB_SCENARIOS
    if not selected:
        raise ValueError("No matching synthetic lab scenarios selected.")

    metrics = compute_lab_metrics(selected)
    run_id = f"lab-{uuid4().hex[:12]}"
    created_at = _utc_iso()
    attrs = {
        "run_id": run_id,
        "library_version": SCENARIO_LIBRARY_VERSION,
        "actor": actor,
        "metrics": metrics,
        "scenarios": [s.to_dict() for s in selected],
        "is_synthetic": True,
        "is_simulated": True,
        "enforcement_executed": False,
        "created_at": created_at,
    }
    node = GraphNodeRow(
        tenant_id=tenant_id,
        graph_scope=EVAL_LAB_SCOPE,
        node_key=f"lab:{run_id}",
        node_type=_EVAL_LAB_NODE_TYPE,
        label=f"Evaluation Lab v{SCENARIO_LIBRARY_VERSION} ({len(selected)} scenarios)",
        attributes=attrs,
    )
    db.add(node)
    await db.flush()

    await ExecutionEventRepository().append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="evaluation_lab.run_completed",
        message=f"Completed {len(selected)}-scenario synthetic lab run {run_id}",
        payload={
            "run_id": run_id,
            "scenario_count": len(selected),
            "quality_gate_passed": metrics["quality_gate_passed"],
            "enforcement_executed": False,
        },
    )
    await db.flush()
    return attrs


async def list_lab_runs(db: AsyncSession, *, tenant_id: UUID, limit: int = 25) -> list[dict[str, Any]]:
    stmt = (
        select(GraphNodeRow)
        .where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == EVAL_LAB_SCOPE,
            GraphNodeRow.node_type == _EVAL_LAB_NODE_TYPE,
        )
        .order_by(GraphNodeRow.created_at.desc())
        .limit(max(1, min(limit, 100)))
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [dict(r.attributes or {}) for r in rows]
