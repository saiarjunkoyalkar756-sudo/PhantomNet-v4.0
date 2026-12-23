"""Phase 3 tests: BackgroundExecutionManager, memory search, usage budgets, tool permissions, and human interactions."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.runtime.interactions import HumanInteractionService, InteractionConflictError
from backend_api.runtime.memory_service import search_memory_records
from backend_api.runtime.scheduler import BackgroundExecutionManager
from backend_api.runtime.tool_registry import ProductivityToolRegistry, ToolPermissionError
from backend_api.runtime.usage_service import BudgetExceededError, check_token_budget, record_provider_usage
from backend_api.shared.database import (
    AgentIntentRow,
    AgentSessionRow,
    Base,
    MemoryRecordRow,
    TaskSessionRow,
    Tenant,
    ToolExecutionRow,
    WorkerLeaseRow,
)


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@pytest.fixture()
async def p3_factory(tmp_path):
    db_path = tmp_path / "runtime_phase3.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
    event.listen(engine.sync_engine, "connect", _enable_sqlite_fk)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    yield factory
    await engine.dispose()


async def _seed_tenants_and_tasks(factory, count: int = 2):
    t1, t2 = uuid4(), uuid4()
    task_ids = []
    async with factory() as session:
        session.add(Tenant(id=t1, name=f"t1-{t1.hex[:6]}"))
        session.add(Tenant(id=t2, name=f"t2-{t2.hex[:6]}"))
        await session.flush()
        ses = AgentSessionRow(tenant_id=t1, title="S1", agent_key="planner", status="active")
        session.add(ses)
        await session.flush()
        for idx in range(count):
            t = TaskSessionRow(
                tenant_id=t1,
                agent_session_id=ses.id,
                title=f"Concurrent Doc Task {idx + 1}",
                summary="Extract bullet requirements. Build structured summary.",
                status="created",
                progress=0,
                agent_key="planner",
            )
            session.add(t)
            await session.flush()
            task_ids.append(t.id)
        await session.commit()
    return t1, t2, task_ids


@pytest.mark.asyncio
async def test_background_manager_concurrent_duplicate_prevention_and_recovery(p3_factory):
    t1, _t2, task_ids = await _seed_tenants_and_tasks(p3_factory, count=2)
    bg = BackgroundExecutionManager(p3_factory, max_concurrent_tasks=2)

    # Start task 1 twice -> second call must NOT spawn a duplicate runner
    task1, started_1 = await bg.start_background(tenant_id=t1, task_id=task_ids[0], concurrency=2)
    _task1_dup, started_dup = await bg.start_background(tenant_id=t1, task_id=task_ids[0], concurrency=2)
    assert started_1 is True
    assert started_dup is False
    assert task1.status == "queued"

    # Start task 2 concurrently
    _task2, started_2 = await bg.start_background(tenant_id=t1, task_id=task_ids[1], concurrency=2)
    assert started_2 is True

    await bg.wait_for_task(task_ids[0], timeout=15.0)
    await bg.wait_for_task(task_ids[1], timeout=15.0)

    async with p3_factory() as session:
        for tid in task_ids:
            row = (await session.execute(select(TaskSessionRow).where(TaskSessionRow.id == tid))).scalar_one()
            assert row.status == "completed"
            assert row.progress == 100

    # Startup recovery of orphaned running task + expired lease
    async with p3_factory() as session:
        orphan = TaskSessionRow(tenant_id=t1, title="Orphan", status="running", progress=25, agent_key="planner")
        session.add(orphan)
        await session.flush()
        intent = AgentIntentRow(
            tenant_id=t1, task_id=orphan.id, idempotency_key="k1", title="Stuck", status="claimed", attempts=1, max_attempts=3
        )
        session.add(intent)
        await session.flush()
        session.add(
            WorkerLeaseRow(
                tenant_id=t1,
                intent_id=intent.id,
                worker_id="dead-w",
                lease_token="tok",
                expires_at=datetime.now(timezone.utc) - timedelta(seconds=10),
            )
        )
        await session.commit()

    rec = await bg.recover_on_startup(tenant_id=t1)
    assert rec["recovered_leases"] == 1
    assert rec["orphaned_tasks"] == 1
    assert await bg.shutdown() == 0


@pytest.mark.asyncio
async def test_memory_keyword_search_and_tenant_isolation(p3_factory):
    t1, t2, _ = await _seed_tenants_and_tasks(p3_factory, count=1)
    async with p3_factory() as session:
        session.add(
            MemoryRecordRow(
                tenant_id=t1,
                memory_type="semantic",
                title="PostgreSQL Migration Note",
                content="Use UUIDString for VARCHAR(36) tenant_id columns.",
                tags=["project", "postgres"],
                confidence=0.95,
            )
        )
        session.add(
            MemoryRecordRow(
                tenant_id=t2,
                memory_type="semantic",
                title="Foreign Tenant Postgres Secret",
                content="Should never leak to tenant 1.",
                tags=["project"],
                confidence=1.0,
            )
        )
        await session.commit()

        results = await search_memory_records(session, tenant_id=t1, query="PostgreSQL tenant", scope_tag="project")
        assert len(results) == 1
        assert results[0]["match_mode"] == "keyword_and_tag"
        assert results[0]["title"] == "PostgreSQL Migration Note"
        assert results[0]["relevance_score"] > 0


@pytest.mark.asyncio
async def test_provider_usage_and_budget_enforcement(p3_factory):
    t1, _t2, task_ids = await _seed_tenants_and_tasks(p3_factory, count=1)
    async with p3_factory() as session:
        await record_provider_usage(
            session,
            tenant_id=t1,
            task_id=task_ids[0],
            provider="gemini",
            model="gemini-2.5-flash",
            input_tokens=400,
            output_tokens=200,
            latency_ms=350,
        )
        await session.commit()

        totals = await check_token_budget(session, tenant_id=t1, task_id=task_ids[0], max_task_tokens=1000)
        assert totals["task_tokens"] == 600

        with pytest.raises(BudgetExceededError):
            await check_token_budget(session, tenant_id=t1, task_id=task_ids[0], max_task_tokens=500)


@pytest.mark.asyncio
async def test_tool_registry_permissions_and_audit(p3_factory):
    t1, _t2, task_ids = await _seed_tenants_and_tasks(p3_factory, count=1)
    reg = ProductivityToolRegistry()

    async with p3_factory() as session:
        # Viewer capability allows text.stats
        res = await reg.invoke(
            session,
            tenant_id=t1,
            tool_id="text.stats",
            raw_input={"text": "Hello world\nSecond line"},
            granted_capabilities=frozenset({"alerts:read"}),
            task_id=task_ids[0],
        )
        assert res["output"]["line_count"] == 2

        # Viewer lacks cases:write for report.format_markdown
        with pytest.raises(ToolPermissionError):
            await reg.invoke(
                session,
                tenant_id=t1,
                tool_id="report.format_markdown",
                raw_input={"title": "R", "items": ["a"]},
                granted_capabilities=frozenset({"alerts:read"}),
            )
        await session.commit()

        audits = (await session.execute(select(ToolExecutionRow).where(ToolExecutionRow.tenant_id == t1))).scalars().all()
        assert len(audits) == 1
        assert audits[0].tool_id == "text.stats"


@pytest.mark.asyncio
async def test_human_interaction_pause_respond_and_duplicate_conflict(p3_factory):
    t1, t2, task_ids = await _seed_tenants_and_tasks(p3_factory, count=1)
    svc = HumanInteractionService()

    async with p3_factory() as session:
        # Move task to running first
        task = (await session.execute(select(TaskSessionRow).where(TaskSessionRow.id == task_ids[0]))).scalar_one()
        task.status = "running"
        await session.commit()

    async with p3_factory() as session:
        req = await svc.request_input(
            session,
            tenant_id=t1,
            task_id=task_ids[0],
            question="Should the report include executive summary?",
            options=["Yes", "No"],
        )
        await session.commit()

        task_waiting = (await session.execute(select(TaskSessionRow).where(TaskSessionRow.id == task_ids[0]))).scalar_one()
        assert task_waiting.status == "waiting_for_input"

        # Tenant 2 cannot answer Tenant 1's interaction
        with pytest.raises(LookupError):
            await svc.respond(session, tenant_id=t2, interaction_id=req.id, response_text="Yes", responded_by="t2-op")

        answered = await svc.respond(session, tenant_id=t1, interaction_id=req.id, response_text="Yes", responded_by="t1-op")
        assert answered.status == "answered"
        await session.commit()

        task_resumed = (await session.execute(select(TaskSessionRow).where(TaskSessionRow.id == task_ids[0]))).scalar_one()
        assert task_resumed.status == "queued"

        # Duplicate response must fail
        with pytest.raises(InteractionConflictError):
            await svc.respond(session, tenant_id=t1, interaction_id=req.id, response_text="No", responded_by="t1-op")
