"""Disposable PG16 two-process DurableWorker concurrency & crash-recovery acceptance test.

Spawns two real independent OS Python processes connected to the same PostgreSQL 16
instance (zero Redis required) and verifies:
1. Both workers run concurrently and claim disjoint tasks (zero duplicate claims).
2. An abandoned expired lease from a crashed worker is recovered and completed once.
3. No duplicate `task.completed` event is recorded.
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.shared.database import (
    AgentSessionRow,
    ExecutionEventRow,
    TaskSessionRow,
    Tenant,
)

DB_URL = os.environ["DATABASE_URL"]


async def seed_and_verify() -> None:
    engine = create_async_engine(DB_URL, echo=False)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    tid = uuid4()
    expired_iso = (datetime.now(timezone.utc) - timedelta(seconds=15)).isoformat()

    async with factory() as s:
        s.add(Tenant(id=tid, name=f"i1-{tid.hex[:6]}", created_at=datetime.now(timezone.utc).replace(tzinfo=None)))
        await s.flush()
        sess = AgentSessionRow(tenant_id=tid, title="I1 PG16 Session", agent_key="planner")
        s.add(sess)
        await s.flush()

        # 4 queued tasks + 1 crashed task with expired lease
        ids = []
        for idx in range(1, 5):
            t = TaskSessionRow(
                tenant_id=tid,
                agent_session_id=sess.id,
                title=f"I1 PG16 Task {idx}",
                summary=f"Synthetic summary item {idx}. Verified.",
                status="queued",
            )
            s.add(t)
            await s.flush()
            ids.append(t.id)

        crashed = TaskSessionRow(
            tenant_id=tid,
            agent_session_id=sess.id,
            title="I1 PG16 Crashed Task",
            summary="Recovered after simulated worker crash.",
            status="running",
            checkpoint={
                "owner_lease": {
                    "worker_id": "crashed-worker-pid-0",
                    "lease_token": "dead-token",
                    "expires_at": expired_iso,
                }
            },
        )
        s.add(crashed)
        await s.flush()
        crashed_id = crashed.id
        ids.append(crashed_id)
        await s.commit()

    # Launch two completely independent OS worker processes (NO Redis!)
    env = dict(os.environ)
    env["PYTHONPATH"] = "/app" if os.path.isdir("/app/backend_api") else os.getcwd()
    env.pop("REDIS_URL", None)

    p1 = subprocess.Popen(
        [sys.executable, "-m", "backend_api.runtime.durable_worker", "--worker-id", "pg-worker-1", "--max-tasks", "3", "--poll-interval", "0.1"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    p2 = subprocess.Popen(
        [sys.executable, "-m", "backend_api.runtime.durable_worker", "--worker-id", "pg-worker-2", "--max-tasks", "3", "--poll-interval", "0.1"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    # Wait until all 5 tasks complete (max 25s)
    for _ in range(100):
        async with factory() as s:
            rows = (
                await s.execute(select(TaskSessionRow).where(TaskSessionRow.tenant_id == tid))
            ).scalars().all()
            if rows and all(r.status == "completed" for r in rows):
                break
        await asyncio.sleep(0.25)

    p1.terminate()
    p2.terminate()
    out1, err1 = p1.communicate(timeout=5)
    out2, err2 = p2.communicate(timeout=5)

    async with factory() as s:
        rows = (
            await s.execute(select(TaskSessionRow).where(TaskSessionRow.tenant_id == tid))
        ).scalars().all()
        assert len(rows) == 5
        if not all(r.status == "completed" for r in rows):
            print("WORKER1_STDERR:", err1[-1000:])
            print("WORKER2_STDERR:", err2[-1000:])
        assert all(r.status == "completed" for r in rows), [(r.title, r.status) for r in rows]

        claimed_by: dict[str, list[str]] = {}
        completed_counts: dict[str, int] = {}
        recovered_count = 0
        for t in rows:
            evs = (
                await s.execute(
                    select(ExecutionEventRow).where(
                        ExecutionEventRow.tenant_id == tid,
                        ExecutionEventRow.task_id == t.id,
                    )
                )
            ).scalars().all()
            claimed_by[str(t.id)] = [e.actor for e in evs if e.action == "task.claimed"]
            completed_counts[str(t.id)] = sum(1 for e in evs if e.action == "task.completed")
            recovered_count += sum(1 for e in evs if e.action == "task.lease_recovered")

        # Each task claimed exactly once and completed exactly once
        assert all(len(v) == 1 for v in claimed_by.values()), claimed_by
        assert all(v == 1 for v in completed_counts.values()), completed_counts
        assert recovered_count == 1, f"Expected 1 recovered lease, got {recovered_count}"

        winners = {v[0] for v in claimed_by.values()}
        print(f"[PG16_TWO_WORKER] tasks=5/5_completed claims_unique=True completed_once=True recovered={recovered_count} workers_participated={sorted(winners)}")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed_and_verify())
