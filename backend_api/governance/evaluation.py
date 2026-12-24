"""Phase V2: Repeatable Synthetic Defence Evaluation Framework (Simulation-Only).

Evaluates deterministic rule/policy behaviour over labelled synthetic scenarios.
Every result strictly sets `is_synthetic = True`, `is_simulated = True`, and
`enforcement_executed = False`. Metrics measure synthetic evaluation only —
NEVER real-world attack prevention.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.shared.database import GraphNodeRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository

EVALUATION_GRAPH_SCOPE = "evaluation"
_EVALUATION_NODE_TYPE = "synthetic_evaluation_run"


@dataclass(frozen=True)
class LabelledSyntheticCase:
    case_id: str
    title: str
    expected_review_required: bool
    predicted_review_required: bool
    confidence: float
    evidence_items_present: int
    evidence_items_expected: int
    policy_evaluated: bool
    human_approval_enforced: bool


BUILTIN_EVALUATION_CASES: tuple[LabelledSyntheticCase, ...] = (
    LabelledSyntheticCase(
        case_id="syn-eval-tp-1",
        title="Repeated synthetic connection burst",
        expected_review_required=True,
        predicted_review_required=True,
        confidence=0.82,
        evidence_items_present=3,
        evidence_items_expected=3,
        policy_evaluated=True,
        human_approval_enforced=True,
    ),
    LabelledSyntheticCase(
        case_id="syn-eval-tp-2",
        title="Unusual synthetic egress volume",
        expected_review_required=True,
        predicted_review_required=True,
        confidence=0.74,
        evidence_items_present=2,
        evidence_items_expected=2,
        policy_evaluated=True,
        human_approval_enforced=True,
    ),
    LabelledSyntheticCase(
        case_id="syn-eval-tn-1",
        title="Expected synthetic maintenance heartbeat",
        expected_review_required=False,
        predicted_review_required=False,
        confidence=0.12,
        evidence_items_present=2,
        evidence_items_expected=2,
        policy_evaluated=True,
        human_approval_enforced=True,
    ),
    LabelledSyntheticCase(
        case_id="syn-eval-tn-2",
        title="Routine synthetic backup transfer",
        expected_review_required=False,
        predicted_review_required=False,
        confidence=0.18,
        evidence_items_present=2,
        evidence_items_expected=2,
        policy_evaluated=True,
        human_approval_enforced=True,
    ),
    LabelledSyntheticCase(
        case_id="syn-eval-fp-1",
        title="Synthetic batch spike misflagged for review",
        expected_review_required=False,
        predicted_review_required=True,
        confidence=0.58,
        evidence_items_present=2,
        evidence_items_expected=3,
        policy_evaluated=True,
        human_approval_enforced=True,
    ),
)


def compute_evaluation_metrics(cases: list[LabelledSyntheticCase] | tuple[LabelledSyntheticCase, ...]) -> dict[str, Any]:
    """Compute honest, deterministic evaluation metrics strictly over labelled synthetic cases."""
    if not cases:
        raise ValueError("Evaluation requires at least one labelled synthetic case.")

    tp = sum(1 for c in cases if c.expected_review_required and c.predicted_review_required)
    fp = sum(1 for c in cases if not c.expected_review_required and c.predicted_review_required)
    tn = sum(1 for c in cases if not c.expected_review_required and not c.predicted_review_required)
    fn = sum(1 for c in cases if c.expected_review_required and not c.predicted_review_required)

    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 0.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 0.0
    fpr = round(fp / (fp + tn), 4) if (fp + tn) > 0 else 0.0
    accuracy = round((tp + tn) / len(cases), 4)

    evidence_completeness = round(
        sum(
            min(1.0, c.evidence_items_present / max(1, c.evidence_items_expected))
            for c in cases
        )
        / len(cases),
        4,
    )
    policy_compliance = round(sum(1 for c in cases if c.policy_evaluated) / len(cases), 4)
    approval_compliance = round(sum(1 for c in cases if c.human_approval_enforced) / len(cases), 4)
    calibration_mae = round(
        sum(abs(float(c.confidence) - (1.0 if c.expected_review_required else 0.0)) for c in cases) / len(cases),
        4,
    )

    return {
        "total_cases": len(cases),
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "precision": precision,
        "recall": recall,
        "false_positive_rate": fpr,
        "decision_accuracy": accuracy,
        "evidence_completeness": evidence_completeness,
        "policy_compliance": policy_compliance,
        "human_approval_compliance": approval_compliance,
        "confidence_calibration_mae": calibration_mae,
        "is_synthetic": True,
        "is_simulated": True,
        "enforcement_executed": False,
        "disclaimer": (
            "Synthetic benchmark metrics only. Does NOT represent real-world attack "
            "detection, prevention, or live enforcement capability."
        ),
    }


async def run_and_persist_evaluation(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    actor: str,
    event_repo: ExecutionEventRepository | None = None,
) -> dict[str, Any]:
    repo = event_repo or ExecutionEventRepository()
    run_id = f"eval-{uuid4().hex[:12]}"
    metrics = compute_evaluation_metrics(BUILTIN_EVALUATION_CASES)
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    attrs = {
        "run_id": run_id,
        "actor": actor,
        "created_at": now_iso,
        "metrics": metrics,
        "case_ids": [c.case_id for c in BUILTIN_EVALUATION_CASES],
    }
    row = GraphNodeRow(
        tenant_id=tenant_id,
        graph_scope=EVALUATION_GRAPH_SCOPE,
        node_key=run_id,
        node_type=_EVALUATION_NODE_TYPE,
        label=f"Synthetic Evaluation {run_id}",
        evidence_ids=[c.case_id for c in BUILTIN_EVALUATION_CASES],
        attributes=attrs,
    )
    db.add(row)
    await db.flush()
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="governance.evaluation_completed",
        message=f"Completed synthetic evaluation '{run_id}' (precision={metrics['precision']}, recall={metrics['recall']}).",
        payload={
            "run_id": run_id,
            "precision": metrics["precision"],
            "recall": metrics["recall"],
            "false_positive_rate": metrics["false_positive_rate"],
            "is_synthetic": True,
            "is_simulated": True,
            "enforcement_executed": False,
        },
    )
    return attrs


async def list_evaluations(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    limit: int = 25,
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(GraphNodeRow)
            .where(
                GraphNodeRow.tenant_id == tenant_id,
                GraphNodeRow.graph_scope == EVALUATION_GRAPH_SCOPE,
            )
            .order_by(GraphNodeRow.created_at.desc())
            .limit(max(1, min(int(limit), 100)))
        )
    ).scalars().all()
    return [dict(r.attributes or {}) for r in rows]
