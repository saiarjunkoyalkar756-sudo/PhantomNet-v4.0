"""Phase I1 tests: durable task claiming, lease heartbeat/renewal, recovery & stale protection."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.runtime.durable_worker import (
    DurableWorker,
    claim_next_task,
    recover_expired_task_leases,
    release_task_lease_if_owned,
    renew_task_lease,
)
from backend_api.runtime.worker import WorkerPool
from backend_api.shared.database import (
    AgentIntentRow,
    AgentSessionRow,
    Base,
    ExecutionEventRow,
    TaskSessionRow,
    Tenant,
    WorkerLeaseRow,
)


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


async def _seed_db(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'i1.db'}", echo=False)
    event.listen(engine.sync_engine, "connect", _enable_sqlite_fk)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    tid = uuid4()
    async with factory() as s:
        s.add(Tenant(id=tid, name=f"t-{tid.hex[:6]}"))
        await s.flush()
        sess = AgentSessionRow(tenant_id=tid, title="S", agent_key="planner")
        s.add(sess)
        await s.flush()
        await s.commit()
        return engine, factory, tid, sess.id


@pytest.mark.asyncio
async def test_claim_single_owner_and_multi_task_distribution(tmp_path):
    engine, factory, tid, sess_id = await _seed_db(tmp_path)
    async with factory() as s:
        t1 = TaskSessionRow(tenant_id=tid, agent_session_id=sess_id, title="T1", status="queued")
        t2 = TaskSessionRow(tenant_id=tid, agent_session_id=sess_id, title="T2", status="queued")
        s.add_all([t1, t2])
        await s.commit()
        id1, id2 = t1.id, t2.id

    c1 = await claim_next_task(factory, worker_id="w1", lease_ttl_sec=30)
    c2 = await claim_next_task(factory, worker_id="w2", lease_ttl_sec=30)
    c3 = await claim_next_task(factory, worker_id="w3", lease_ttl_sec=30)
    assert c1 is not None and c2 is not None and c3 is None
    assert {c1[1], c2[1]} == {id1, id2}
    await engine.dispose()


@pytest.mark.asyncio
async def test_lease_renewal_and_stale_worker_protection(tmp_path):
    engine, factory, tid, sess_id = await _seed_db(tmp_path)
    async with factory() as s:
        t = TaskSessionRow(tenant_id=tid, agent_session_id=sess_id, title="Lease", status="queued")
        s.add(t)
        await s.commit()
        task_id = t.id

    claimed = await claim_next_task(factory, worker_id="w1", lease_ttl_sec=15)
    assert claimed is not None
    _, _, tok1 = claimed

    assert await renew_task_lease(factory, tenant_id=tid, task_id=task_id, worker_id="w1", lease_token=tok1, lease_ttl_sec=30) is True
    assert await renew_task_lease(factory, tenant_id=tid, task_id=task_id, worker_id="w2", lease_token=tok1, lease_ttl_sec=30) is False
    assert await renew_task_lease(factory, tenant_id=tid, task_id=task_id, worker_id="w1", lease_token="wrong", lease_ttl_sec=30) is False

    # Stale worker with wrong token cannot release/overwrite lease
    ok = await release_task_lease_if_owned(
        factory, tenant_id=tid, task_id=task_id, lease_token="stale-token", worker_id="w-stale", fallback_status="failed"
    )
    assert ok is False

    async with factory() as s:
        row = (await s.execute(select(TaskSessionRow).where(TaskSessionRow.id == task_id))).scalar_one()
        assert row.status == "planning"
        ev = (
            await s.execute(
                select(ExecutionEventRow).where(
                    ExecutionEventRow.task_id == task_id,
                    ExecutionEventRow.action == "worker.stale_result_dropped",
                )
            )
        ).scalar_one()
        assert ev.level == "warn"
    await engine.dispose()


@pytest.mark.asyncio
async def test_expired_lease_recovery_and_completion(tmp_path):
    engine, factory, tid, sess_id = await _seed_db(tmp_path)
    expired_iso = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
    async with factory() as s:
        t = TaskSessionRow(
            tenant_id=tid,
            agent_session_id=sess_id,
            title="Crashed Task",
            summary="Alpha. Beta.",
            status="running",
            checkpoint={"owner_lease": {"worker_id": "dead-worker", "lease_token": "old", "expires_at": expired_iso}},
        )
        s.add(t)
        await s.commit()
        task_id = t.id

    rec = await recover_expired_task_leases(factory, tenant_id=tid)
    assert rec["recovered_tasks"] == 1

    # New worker runs recovered task to completion with zero Redis dependency
    worker = DurableWorker(factory, worker_id="w-recovery", lease_ttl_sec=30, poll_interval_sec=0.05)
    assert await worker.run_once() is True

    async with factory() as s:
        row = (await s.execute(select(TaskSessionRow).where(TaskSessionRow.id == task_id))).scalar_one()
        assert row.status == "completed"
        assert "owner_lease" not in (row.checkpoint or {})
        actions = [
            e.action
            for e in (
                await s.execute(select(ExecutionEventRow).where(ExecutionEventRow.task_id == task_id))
            ).scalars().all()
        ]
        assert "task.lease_recovered" in actions
        assert "task.claimed" in actions
        assert actions.count("task.completed") == 1
    await engine.dispose()


@pytest.mark.asyncio
async def test_worker_pool_intent_lease_renewal(tmp_path):
    engine, factory, tid, sess_id = await _seed_db(tmp_path)
    async with factory() as s:
        t = TaskSessionRow(tenant_id=tid, agent_session_id=sess_id, title="T", status="running")
        s.add(t)
        await s.flush()
        intent = AgentIntentRow(tenant_id=tid, task_id=t.id, idempotency_key="k1", intent_type="generic", title="Step", status="claimed")
        s.add(intent)
        await s.flush()
        s.add(
            WorkerLeaseRow(
                tenant_id=tid,
                intent_id=intent.id,
                worker_id="w1",
                lease_token="tok-123",
                expires_at=datetime.now(timezone.utc) + timedelta(seconds=5),
            )
        )
        await s.commit()
        intent_id = intent.id

    pool = WorkerPool(factory, lease_ttl_sec=60)
    assert await pool.renew_lease(tenant_id=tid, intent_id=intent_id, lease_token="tok-123") is True
    assert await pool.renew_lease(tenant_id=tid, intent_id=intent_id, lease_token="wrong") is False
    await engine.dispose()
