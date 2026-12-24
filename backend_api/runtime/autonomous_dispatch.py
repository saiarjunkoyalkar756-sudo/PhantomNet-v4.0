"""Phase AC: Distributed Runtime & Autonomous Delegation Dispatch.

Provides durable, PostgreSQL-backed dispatch orchestration across multiple
workers with ZERO process-local state required for correctness:
  - Validates parent task & Phase W delegation policies.
  - Dispatches permitted child tasks idempotently using `delegate_task`.
  - Reads live worker leases from `WorkerLeaseRow` and queued tasks from `TaskSessionRow`.
  - Aggregates child task states back into parent task checkpoints with trace continuity.

Semantics: At-least-once dispatch with idempotency keys (NOT claimed as
network-level exactly-once message delivery).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.runtime.multi_agent import (
    DelegationPolicy,
    TERMINAL_TASK_STATUSES,
    delegate_task,
    list_delegations,
)
from backend_api.runtime.observability import ensure_trace_id, scrub_trace_payload
from backend_api.shared.database import TaskSessionRow, WorkerLeaseRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def dispatch_delegation_batch(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    parent_task_id: UUID,
    from_role: str,
    assignments: list[dict[str, Any]],
    actor: str = "orchestrator",
    policy: DelegationPolicy | None = None,
) -> dict[str, Any]:
    """Durably enqueue a bounded batch of delegated child tasks for worker pickup."""
    if not assignments:
        raise ValueError("At least one assignment is required for dispatch.")

    created: list[dict[str, Any]] = []
    for idx, item in enumerate(assignments):
        to_role = str(item.get("to_role") or "").strip()
        goal = str(item.get("goal") or "").strip()
        idem_key = str(item.get("idempotency_key") or f"dispatch:{parent_task_id}:{idx}:{to_role}").strip()
        res = await delegate_task(
            db,
            tenant_id=tenant_id,
            parent_task_id=parent_task_id,
            from_role=from_role,
            to_role=to_role,
            goal=goal,
            actor=actor,
            idempotency_key=idem_key,
            requested_budget=item.get("requested_budget"),
            policy=policy,
        )
        created.append(res)

    trace_id = ensure_trace_id(created[0].get("trace_id") if created else None)
    await ExecutionEventRepository().append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="dispatch.batch_enqueued",
        message=f"Enqueued {len(created)} delegated child task(s) for parent {parent_task_id}",
        task_id=parent_task_id,
        payload=scrub_trace_payload(
            {
                "parent_task_id": str(parent_task_id),
                "trace_id": trace_id,
                "child_count": len(created),
                "semantics": "at_least_once_idempotent",
            }
        ),
    )
    await db.flush()
    return {
        "parent_task_id": str(parent_task_id),
        "trace_id": trace_id,
        "dispatched": created,
        "dispatched_count": len(created),
        "semantics": "at_least_once_idempotent",
    }


async def aggregate_parent_results(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    parent_task_id: UUID,
    actor: str = "orchestrator",
) -> dict[str, Any]:
    """Aggregate live persisted child task statuses back into the parent task checkpoint."""
    parent = (
        await db.execute(
            select(TaskSessionRow).where(
                TaskSessionRow.id == parent_task_id,
                TaskSessionRow.tenant_id == tenant_id,
            )
        )
    ).scalar_one_or_none()
    if parent is None:
        raise LookupError(f"Parent task '{parent_task_id}' not found in tenant scope.")

    children = await list_delegations(db, tenant_id=tenant_id, parent_task_id=parent_task_id, limit=250)
    counts: dict[str, int] = {}
    for ch in children:
        st = str(ch.get("status") or "pending")
        counts[st] = counts.get(st, 0) + 1

    total = len(children)
    terminal = sum(v for k, v in counts.items() if k in TERMINAL_TASK_STATUSES)
    all_done = total > 0 and terminal == total
    has_failure = counts.get("failed", 0) > 0 or counts.get("budget_exhausted", 0) > 0
    has_cancelled = counts.get("cancelled", 0) > 0

    if not children:
        agg_status = parent.status
    elif not all_done:
        agg_status = "waiting_on_children"
    elif has_failure:
        agg_status = "completed_with_failures"
    elif has_cancelled:
        agg_status = "cancelled"
    else:
        agg_status = "all_children_completed"

    cp = dict(parent.checkpoint or {})
    cp["dispatch_aggregation"] = {
        "status": agg_status,
        "total_children": total,
        "terminal_children": terminal,
        "counts": counts,
        "updated_at": _utc_iso(),
    }
    parent.checkpoint = cp
    await db.flush()

    await ExecutionEventRepository().append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="dispatch.aggregated",
        message=f"Aggregated {terminal}/{total} child task(s) -> {agg_status}",
        task_id=parent_task_id,
        payload={"status": agg_status, "counts": counts},
    )
    await db.flush()
    return {
        "parent_task_id": str(parent_task_id),
        "aggregation_status": agg_status,
        "total_children": total,
        "terminal_children": terminal,
        "counts": counts,
        "children": children,
    }


async def get_runtime_dispatch_overview(
    db: AsyncSession,
    *,
    tenant_id: UUID,
) -> dict[str, Any]:
    """Return durable worker lease visibility and tenant task queue summary."""
    task_rows = (
        await db.execute(
            select(TaskSessionRow)
            .where(TaskSessionRow.tenant_id == tenant_id)
            .order_by(TaskSessionRow.updated_at.desc())
            .limit(100)
        )
    ).scalars().all()

    status_counts: dict[str, int] = {}
    for row in task_rows:
        status_counts[row.status] = status_counts.get(row.status, 0) + 1

    # Query leases safely using exact WorkerLeaseRow columns
    leases_raw = (
        await db.execute(
            select(WorkerLeaseRow)
            .where(WorkerLeaseRow.tenant_id == tenant_id)
            .order_by(WorkerLeaseRow.expires_at.desc())
            .limit(50)
        )
    ).scalars().all()

    now = datetime.now(timezone.utc)
    workers = []
    for lease in leases_raw:
        exp = lease.expires_at
        if exp is not None and exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        workers.append(
            {
                "intent_id": str(lease.intent_id),
                "worker_id": str(lease.worker_id),
                "expires_at": exp.isoformat() if exp else None,
                "active": bool(exp and exp > now),
            }
        )

    return {
        "task_status_counts": status_counts,
        "active_leases": workers,
        "active_worker_count": sum(1 for w in workers if w["active"]),
        "semantics": "at_least_once_idempotent",
    }
