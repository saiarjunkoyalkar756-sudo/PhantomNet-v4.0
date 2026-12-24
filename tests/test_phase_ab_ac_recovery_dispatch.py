"""Phase AB & AC tests: recovery planning (simulation-only) and durable autonomous dispatch."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.runtime.autonomous_dispatch import (
    aggregate_parent_results,
    dispatch_delegation_batch,
    get_runtime_dispatch_overview,
)
from backend_api.runtime.recovery_service import (
    RecoveryPlanError,
    approve_recovery_plan,
    create_recovery_plan,
    list_recovery_plans,
    simulate_and_verify_recovery,
)
from backend_api.shared.database import Base, TaskSessionRow, Tenant


async def _make_sf():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest.mark.asyncio
async def test_recovery_plan_prevents_self_approval_and_requires_verification_evidence():
    engine, sf = await _make_sf()
    try:
        t1, t2 = uuid4(), uuid4()
        async with sf() as db:
            db.add(Tenant(id=str(t1), name=f"ab-t1-{t1.hex[:6]}"))
            db.add(Tenant(id=str(t2), name=f"ab-t2-{t2.hex[:6]}"))
            await db.commit()

        async with sf() as db:
            plan = await create_recovery_plan(
                db,
                tenant_id=t1,
                title="Recover simulated worker crash",
                scenario_key="worker_crash",
                actor="creator-1",
            )
            assert plan["is_simulated"] is True
            assert plan["enforcement_executed"] is False
            assert plan["status"] == "awaiting_approval"

            # Self-approval forbidden
            with pytest.raises(PermissionError):
                await approve_recovery_plan(db, tenant_id=t1, plan_id=plan["plan_id"], reviewer="creator-1")

            # Cannot verify before approval
            with pytest.raises(RecoveryPlanError):
                await simulate_and_verify_recovery(
                    db,
                    tenant_id=t1,
                    plan_id=plan["plan_id"],
                    verification_evidence=["ev-1"],
                )

            approved = await approve_recovery_plan(db, tenant_id=t1, plan_id=plan["plan_id"], reviewer="approver-2")
            assert approved["status"] == "approved"

            # Verification requires evidence
            with pytest.raises(RecoveryPlanError):
                await simulate_and_verify_recovery(
                    db,
                    tenant_id=t1,
                    plan_id=plan["plan_id"],
                    verification_evidence=[],
                )

            verified = await simulate_and_verify_recovery(
                db,
                tenant_id=t1,
                plan_id=plan["plan_id"],
                verification_evidence=["lease_reclaimed_once", "checkpoint_preserved"],
                lessons_learned="Keep lease heartbeat shorter than recovery SLA.",
                actor="approver-2",
            )
            await db.commit()
            assert verified["status"] == "verified"
            assert verified["enforcement_executed"] is False
            assert await list_recovery_plans(db, tenant_id=t2) == []
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_autonomous_dispatch_batch_idempotency_and_parent_aggregation():
    engine, sf = await _make_sf()
    try:
        t1 = uuid4()
        root_id = uuid4()
        async with sf() as db:
            db.add(Tenant(id=str(t1), name=f"ac-t1-{t1.hex[:6]}"))
            db.add(
                TaskSessionRow(
                    id=root_id,
                    tenant_id=t1,
                    title="Autonomous orchestration root",
                    status="running",
                    agent_key="orchestrator",
                    checkpoint={"trace_id": "trc_ac_100", "budget": {"max_tokens": 8000, "max_duration_sec": 300}},
                )
            )
            await db.commit()

        async with sf() as db:
            batch = await dispatch_delegation_batch(
                db,
                tenant_id=t1,
                parent_task_id=root_id,
                from_role="orchestrator",
                assignments=[
                    {"to_role": "investigation", "goal": "Investigate synthetic burst", "idempotency_key": "k-inv"},
                    {"to_role": "evidence", "goal": "Validate provenance", "idempotency_key": "k-ev"},
                ],
                actor="orchestrator",
            )
            assert batch["dispatched_count"] == 2
            assert batch["semantics"] == "at_least_once_idempotent"
            assert batch["trace_id"] == "trc_ac_100"

            # Re-dispatch with same idempotency keys creates zero duplicates
            batch_dup = await dispatch_delegation_batch(
                db,
                tenant_id=t1,
                parent_task_id=root_id,
                from_role="orchestrator",
                assignments=[
                    {"to_role": "investigation", "goal": "Investigate synthetic burst", "idempotency_key": "k-inv"},
                    {"to_role": "evidence", "goal": "Validate provenance", "idempotency_key": "k-ev"},
                ],
                actor="orchestrator",
            )
            assert all(item["deduplicated"] is True for item in batch_dup["dispatched"])

            agg_wait = await aggregate_parent_results(db, tenant_id=t1, parent_task_id=root_id)
            assert agg_wait["aggregation_status"] == "waiting_on_children"

            # Complete all children and re-aggregate
            for item in batch["dispatched"]:
                row = await db.get(TaskSessionRow, UUID(item["child_task_id"]))
                row.status = "completed"
            await db.commit()

            agg_done = await aggregate_parent_results(db, tenant_id=t1, parent_task_id=root_id)
            assert agg_done["aggregation_status"] == "all_children_completed"

            overview = await get_runtime_dispatch_overview(db, tenant_id=t1)
            assert overview["semantics"] == "at_least_once_idempotent"
            assert overview["task_status_counts"]["completed"] == 2
    finally:
        await engine.dispose()
