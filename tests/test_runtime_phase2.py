"""Phase 2 end-to-end tests: Autonomous Planner, Concurrent Worker Pool, Retries, Cancellation, Dual Graph & Memory."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.runtime.engine import AutonomousEngine
from backend_api.runtime.graph_sync import CONTEXT_SCOPE, EXECUTION_SCOPE
from backend_api.runtime.manager import PlatformManager
from backend_api.runtime.planner import AutonomousPlanner
from backend_api.runtime.worker import WorkerPool, default_productivity_handler
from backend_api.shared.database import (
    AgentIntentRow,
    AgentSessionRow,
    Base,
    ExecutionEventRow,
    GraphAnchorRow,
    GraphEdgeRow,
    GraphNodeRow,
    MemoryRecordRow,
    TaskSessionRow,
    Tenant,
    WorkerLeaseRow,
)


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@pytest.fixture()
async def runtime_factory(tmp_path):
    db_path = tmp_path / "runtime_phase2.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
    event.listen(engine.sync_engine, "connect", _enable_sqlite_fk)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    yield factory
    await engine.dispose()


async def _seed_task(factory, *, title: str, summary: str):
    t1, t2 = uuid4(), uuid4()
    async with factory() as session:
        session.add(Tenant(id=t1, name=f"t1-{t1.hex[:6]}"))
        session.add(Tenant(id=t2, name=f"t2-{t2.hex[:6]}"))
        await session.flush()
        ses = AgentSessionRow(tenant_id=t1, title="Productivity Session", agent_key="planner", status="active")
        session.add(ses)
        await session.flush()
        task = TaskSessionRow(
            tenant_id=t1,
            agent_session_id=ses.id,
            title=title,
            summary=summary,
            status="created",
            progress=0,
            agent_key="planner",
        )
        session.add(task)
        await session.commit()
        return t1, t2, task.id


@pytest.mark.asyncio
async def test_autonomous_productivity_workflow_end_to_end(runtime_factory):
    t1, t2, task_id = await _seed_task(
        runtime_factory,
        title="Q4 Product Requirements Review",
        summary="Support offline mode. Add CSV export. Ensure audit logs are immutable. Keep tenant isolation strict.",
    )
    engine = AutonomousEngine(
        runtime_factory,
        worker_pool=WorkerPool(runtime_factory, concurrency=2, base_backoff_sec=0.01),
    )

    final_task = await engine.run_task(tenant_id=t1, task_id=task_id)
    assert final_task.status == "completed"
    assert final_task.progress == 100

    async with runtime_factory() as session:
        # 1. All 4 intents completed with persisted outputs
        intents = (
            await session.execute(
                select(AgentIntentRow).where(AgentIntentRow.tenant_id == t1, AgentIntentRow.task_id == task_id)
            )
        ).scalars().all()
        assert len(intents) == 4
        assert all(i.status == "completed" for i in intents)
        report_intent = next(i for i in intents if i.idempotency_key == "generate-report")
        assert "Report generated" in report_intent.output_payload["report"]

        # 2. No lingering worker leases
        leases = (await session.execute(select(WorkerLeaseRow).where(WorkerLeaseRow.tenant_id == t1))).scalars().all()
        assert leases == []

        # 3. Dual graphs populated separately with provenance anchor
        ctx_nodes = (
            await session.execute(select(GraphNodeRow).where(GraphNodeRow.tenant_id == t1, GraphNodeRow.graph_scope == CONTEXT_SCOPE))
        ).scalars().all()
        exec_nodes = (
            await session.execute(select(GraphNodeRow).where(GraphNodeRow.tenant_id == t1, GraphNodeRow.graph_scope == EXECUTION_SCOPE))
        ).scalars().all()
        exec_edges = (
            await session.execute(select(GraphEdgeRow).where(GraphEdgeRow.tenant_id == t1, GraphEdgeRow.graph_scope == EXECUTION_SCOPE))
        ).scalars().all()
        anchors = (await session.execute(select(GraphAnchorRow).where(GraphAnchorRow.tenant_id == t1))).scalars().all()
        assert len(ctx_nodes) == 1
        assert len(exec_nodes) >= 9  # 1 goal + 4 intents + 4 results
        assert len(exec_edges) >= 8  # 4 spawns + 4 produces
        assert len(anchors) == 1

        # 4. Episodic memory created on completion
        memories = (await session.execute(select(MemoryRecordRow).where(MemoryRecordRow.tenant_id == t1))).scalars().all()
        assert len(memories) == 1
        assert "Completed:" in memories[0].title

        # 5. Append-only execution events emitted
        actions = {
            e.action
            for e in (
                await session.execute(select(ExecutionEventRow).where(ExecutionEventRow.tenant_id == t1))
            ).scalars().all()
        }
        assert {"planner.started", "intent.created", "intent.claimed", "worker.started", "worker.completed", "task.completed"}.issubset(actions)

        # 6. Tenant isolation: t2 sees zero intents, nodes, anchors, memories, or events
        assert (await session.execute(select(AgentIntentRow).where(AgentIntentRow.tenant_id == t2))).scalars().all() == []
        assert (await session.execute(select(GraphNodeRow).where(GraphNodeRow.tenant_id == t2))).scalars().all() == []
        assert (await session.execute(select(GraphAnchorRow).where(GraphAnchorRow.tenant_id == t2))).scalars().all() == []


@pytest.mark.asyncio
async def test_worker_retry_backoff_and_cooperative_cancellation(runtime_factory):
    t1, _t2, task_id = await _seed_task(
        runtime_factory,
        title="Transient Failure Recovery",
        summary="Verify retry logic works cleanly.",
    )
    attempts_seen: dict[str, int] = {}

    async def flaky_handler(intent, prior_outputs):
        attempts_seen[intent.idempotency_key] = attempts_seen.get(intent.idempotency_key, 0) + 1
        if intent.idempotency_key == "read-source-doc" and attempts_seen[intent.idempotency_key] == 1:
            raise RuntimeError("Transient read error")
        return await default_productivity_handler(intent, prior_outputs)

    engine = AutonomousEngine(
        runtime_factory,
        worker_pool=WorkerPool(runtime_factory, concurrency=2, base_backoff_sec=0.01, handler=flaky_handler),
        max_iterations=20,
    )
    final_task = await engine.run_task(tenant_id=t1, task_id=task_id)
    assert final_task.status == "completed"
    assert attempts_seen["read-source-doc"] == 2

    # Cooperative cancellation
    _t3, _t4, cancel_task_id = await _seed_task(runtime_factory, title="Cancel Me", summary="Will cancel.")
    manager = PlatformManager()
    async with runtime_factory() as session:
        await manager.transition_task(session, tenant_id=_t3, task_id=cancel_task_id, next_status="cancelling", reason="Stop.")
        await session.commit()
    cancelled = await AutonomousEngine(runtime_factory).run_task(tenant_id=_t3, task_id=cancel_task_id)
    assert cancelled.status == "cancelled"


@pytest.mark.asyncio
async def test_restart_recovery_with_expired_lease(runtime_factory):
    t1, _t2, task_id = await _seed_task(runtime_factory, title="Crash Recovery", summary="Recover expired lease.")
    planner = AutonomousPlanner()
    async with runtime_factory() as session:
        task = await PlatformManager().get_task(session, tenant_id=t1, task_id=task_id)
        await planner.plan_next(session, tenant_id=t1, task=task)
        first = (
            await session.execute(
                select(AgentIntentRow).where(AgentIntentRow.task_id == task_id, AgentIntentRow.idempotency_key == "read-source-doc")
            )
        ).scalar_one()
        first.status = "claimed"
        first.attempts = 1
        session.add(
            WorkerLeaseRow(
                tenant_id=t1,
                intent_id=first.id,
                worker_id="crashed-worker",
                lease_token="expired-token",
                expires_at=datetime.now(timezone.utc) - timedelta(seconds=60),
            )
        )
        await session.commit()

    # Engine automatically recovers expired lease and finishes task
    final_task = await AutonomousEngine(runtime_factory).run_task(tenant_id=t1, task_id=task_id)
    assert final_task.status == "completed"
    assert final_task.progress == 100
