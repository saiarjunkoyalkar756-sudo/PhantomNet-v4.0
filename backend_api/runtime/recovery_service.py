"""Phase AB: Resilience & Recovery Planning Engine (Simulation-Only).

Models structured recovery plans, objectives, service dependencies, approval
gates, and simulated verification criteria. Reuses `GraphNodeRow`
(`graph_scope="recovery_plan"`) and append-only `ExecutionEventRepository` —
zero database migrations required.

All recovery executions are strictly simulated (`is_simulated=True`,
`enforcement_executed=False`). Recovery success requires explicit verification
evidence; it is never assumed automatically.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.runtime.observability import scrub_trace_payload
from backend_api.shared.database import GraphNodeRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository

RECOVERY_GRAPH_SCOPE = "recovery_plan"
_RECOVERY_NODE_TYPE = "recovery_plan"

RECOVERY_STATUSES: frozenset[str] = frozenset(
    {"draft", "awaiting_approval", "approved", "simulated", "verified", "failed", "cancelled"}
)

SYNTHETIC_FAILURE_SCENARIOS: dict[str, dict[str, Any]] = {
    "worker_crash": {
        "title": "Worker crash mid-task with expired lease",
        "dependencies": ["postgres", "worker_pool"],
        "objective": "Reclaim expired lease and resume from latest checkpoint without duplicate side effects.",
        "verification_criteria": ["lease_reclaimed_once", "checkpoint_preserved", "single_completion_event"],
    },
    "provider_outage": {
        "title": "Primary LLM provider 503 outage",
        "dependencies": ["provider_failover_pool"],
        "objective": "Open circuit breaker and route to fallback provider or deterministic planner honestly.",
        "verification_criteria": ["circuit_breaker_opened", "fallback_recorded", "no_secret_leak"],
    },
    "redis_unavailable": {
        "title": "Redis unavailable during task execution",
        "dependencies": ["postgres", "redis"],
        "objective": "Degrade gracefully while preserving PostgreSQL durability and readiness visibility.",
        "verification_criteria": ["postgres_state_intact", "degraded_status_visible"],
    },
    "duplicate_event": {
        "title": "Duplicate event delivery across retries",
        "dependencies": ["postgres", "execution_events"],
        "objective": "Ensure idempotency key deduplicates task effects.",
        "verification_criteria": ["single_child_task_created", "deduplicated_flag_true"],
    },
    "delegation_timeout": {
        "title": "Child agent delegation timeout",
        "dependencies": ["multi_agent_runtime"],
        "objective": "Propagate cancellation/failure cleanly and preserve parent audit trail.",
        "verification_criteria": ["descendants_cancelled", "audit_event_recorded"],
    },
}


class RecoveryPlanError(ValueError):
    """Raised on invalid recovery plan transitions or missing verification evidence."""


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _serialize(row: GraphNodeRow) -> dict[str, Any]:
    a = dict(row.attributes or {})
    return {
        "plan_id": str(a.get("plan_id") or row.id),
        "title": row.label,
        "scenario_key": str(a.get("scenario_key") or "custom"),
        "objective": str(a.get("objective") or ""),
        "priority": str(a.get("priority") or "medium"),
        "dependencies": list(a.get("dependencies") or []),
        "steps": list(a.get("steps") or []),
        "verification_criteria": list(a.get("verification_criteria") or []),
        "verification_evidence": list(a.get("verification_evidence") or []),
        "status": str(a.get("status") or "draft"),
        "requires_human_approval": True,
        "approved_by": a.get("approved_by"),
        "created_by": str(a.get("created_by") or "operator"),
        "is_simulated": True,
        "enforcement_executed": False,
        "lessons_learned": str(a.get("lessons_learned") or ""),
        "created_at": a.get("created_at"),
        "updated_at": a.get("updated_at"),
    }


async def _load_plan(db: AsyncSession, *, tenant_id: UUID, plan_id: str) -> GraphNodeRow:
    stmt = select(GraphNodeRow).where(
        GraphNodeRow.tenant_id == tenant_id,
        GraphNodeRow.graph_scope == RECOVERY_GRAPH_SCOPE,
        GraphNodeRow.node_type == _RECOVERY_NODE_TYPE,
        GraphNodeRow.node_key == f"rec:{plan_id}",
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    if row is None:
        raise LookupError(f"Recovery plan '{plan_id}' not found in tenant scope.")
    return row


async def create_recovery_plan(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    title: str,
    scenario_key: str = "custom",
    objective: str = "",
    priority: str = "medium",
    dependencies: list[str] | None = None,
    steps: list[str] | None = None,
    verification_criteria: list[str] | None = None,
    actor: str = "operator",
) -> dict[str, Any]:
    clean_title = (title or "").strip()
    if not clean_title:
        raise RecoveryPlanError("Recovery plan title is required.")
    template = SYNTHETIC_FAILURE_SCENARIOS.get(scenario_key, {})
    plan_id = f"rec-{uuid4().hex[:10]}"
    now = _utc_iso()
    attrs = scrub_trace_payload(
        {
            "plan_id": plan_id,
            "scenario_key": scenario_key,
            "objective": (objective or template.get("objective") or "").strip()[:1000],
            "priority": (priority or "medium").strip().lower(),
            "dependencies": list(dependencies or template.get("dependencies") or []),
            "steps": list(steps or ["Assess failure impact", "Isolate simulated scope", "Verify recovery criteria"]),
            "verification_criteria": list(verification_criteria or template.get("verification_criteria") or []),
            "verification_evidence": [],
            "status": "awaiting_approval",
            "requires_human_approval": True,
            "approved_by": None,
            "created_by": actor,
            "is_simulated": True,
            "enforcement_executed": False,
            "lessons_learned": "",
            "created_at": now,
            "updated_at": now,
        }
    )
    row = GraphNodeRow(
        tenant_id=tenant_id,
        graph_scope=RECOVERY_GRAPH_SCOPE,
        node_key=f"rec:{plan_id}",
        node_type=_RECOVERY_NODE_TYPE,
        label=clean_title[:256],
        attributes=attrs,
    )
    db.add(row)
    await db.flush()
    await ExecutionEventRepository().append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="recovery.plan_created",
        message=f"Created simulation-only recovery plan {plan_id}",
        payload={"plan_id": plan_id, "scenario_key": scenario_key, "is_simulated": True},
    )
    await db.flush()
    return _serialize(row)


async def list_recovery_plans(db: AsyncSession, *, tenant_id: UUID, limit: int = 100) -> list[dict[str, Any]]:
    stmt = (
        select(GraphNodeRow)
        .where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == RECOVERY_GRAPH_SCOPE,
            GraphNodeRow.node_type == _RECOVERY_NODE_TYPE,
        )
        .order_by(GraphNodeRow.updated_at.desc())
        .limit(max(1, min(limit, 250)))
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [_serialize(r) for r in rows]


async def approve_recovery_plan(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    plan_id: str,
    reviewer: str,
) -> dict[str, Any]:
    row = await _load_plan(db, tenant_id=tenant_id, plan_id=plan_id)
    attrs = dict(row.attributes or {})
    if str(attrs.get("created_by")) == str(reviewer):
        raise PermissionError("Self-approval forbidden: reviewer must differ from recovery plan creator.")
    if attrs.get("status") != "awaiting_approval":
        raise RecoveryPlanError(f"Plan '{plan_id}' cannot be approved from state '{attrs.get('status')}'.")
    attrs["status"] = "approved"
    attrs["approved_by"] = reviewer
    attrs["updated_at"] = _utc_iso()
    row.attributes = attrs
    row.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await ExecutionEventRepository().append_event(
        db,
        tenant_id=tenant_id,
        actor=reviewer,
        action="recovery.plan_approved",
        message=f"Approved simulation recovery plan {plan_id}",
        payload={"plan_id": plan_id, "approved_by": reviewer},
    )
    await db.flush()
    return _serialize(row)


async def simulate_and_verify_recovery(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    plan_id: str,
    verification_evidence: list[str],
    lessons_learned: str = "",
    actor: str = "operator",
) -> dict[str, Any]:
    """Run simulated recovery and require non-empty verification evidence before marking verified."""
    row = await _load_plan(db, tenant_id=tenant_id, plan_id=plan_id)
    attrs = dict(row.attributes or {})
    if attrs.get("status") not in {"approved", "simulated"}:
        raise RecoveryPlanError("Recovery plan must be human-approved before simulated verification.")
    clean_ev = sorted({str(e).strip() for e in verification_evidence if str(e).strip()})
    if not clean_ev:
        raise RecoveryPlanError("Explicit verification_evidence is required before claiming recovery success.")
    attrs["status"] = "verified"
    attrs["verification_evidence"] = clean_ev
    attrs["lessons_learned"] = (lessons_learned or "").strip()[:1000]
    attrs["updated_at"] = _utc_iso()
    row.attributes = attrs
    row.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await ExecutionEventRepository().append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="recovery.simulation_verified",
        message=f"Verified simulated recovery {plan_id} with {len(clean_ev)} evidence item(s)",
        payload={
            "plan_id": plan_id,
            "evidence_count": len(clean_ev),
            "is_simulated": True,
            "enforcement_executed": False,
        },
    )
    await db.flush()
    return _serialize(row)
