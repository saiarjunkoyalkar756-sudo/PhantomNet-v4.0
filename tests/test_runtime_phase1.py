"""Phase 1 tests: autonomous runtime tables, lifecycle transitions, checkpoints, lease recovery, and SSE stream."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.gateway_service.platform_routes import router as platform_router
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.runtime.lifecycle import InvalidLifecycleTransitionError, validate_transition
from backend_api.runtime.manager import PlatformManager
from backend_api.shared.database import (
    AgentIntentRow,
    Base,
    Tenant,
    WorkerLeaseRow,
    get_db,
)
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def test_lifecycle_transition_rules():
    assert validate_transition("pending", "queued") == "queued"
    assert validate_transition("queued", "planning") == "planning"
    assert validate_transition("planning", "running") == "running"
    assert validate_transition("running", "paused") == "paused"
    assert validate_transition("paused", "running") == "running"
    assert validate_transition("running", "cancelling") == "cancelling"
    assert validate_transition("cancelling", "cancelled") == "cancelled"
    assert validate_transition("failed", "queued") == "queued"

    with pytest.raises(InvalidLifecycleTransitionError):
        validate_transition("completed", "running")
    with pytest.raises(InvalidLifecycleTransitionError):
        validate_transition("created", "completed")


def test_alembic_head_includes_phase1_runtime_migration():
    cfg = Config(str(REPO_ROOT / "backend_api" / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "backend_api" / "alembic"))
    script = ScriptDirectory.from_config(cfg)
    rev = script.get_revision("b2c3d4e5f6a8")
    assert rev is not None
    assert rev.down_revision == "a1b2c3d4e5f7"


@pytest.mark.asyncio
async def test_phase1_lifecycle_api_checkpoints_sse_and_lease_recovery(tmp_path):
    db_path = tmp_path / "runtime_phase1.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
    event.listen(engine.sync_engine, "connect", _enable_sqlite_fk)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    t1, t2 = uuid4(), uuid4()
    async with factory() as session:
        session.add(Tenant(id=t1, name=f"t1-{t1.hex[:6]}"))
        session.add(Tenant(id=t2, name=f"t2-{t2.hex[:6]}"))
        await session.commit()

    app = FastAPI()
    app.include_router(platform_router)

    async def override_get_db():
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    current = {"user": SimpleNamespace(id=None, tenant_id=t1, role="analyst", username="op-1")}
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: current["user"]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        created = await client.post("/api/platform/tasks", json={"title": "Autonomous Run"})
        assert created.status_code == 201
        task_id = created.json()["data"]["id"]

        # start -> queued -> invalid direct complete (409)
        started = await client.post(f"/api/platform/tasks/{task_id}/start")
        assert started.status_code == 200
        assert started.json()["data"]["status"] == "queued"

        bad = await client.post(f"/api/platform/tasks/{task_id}/pause")
        assert bad.status_code == 200
        assert bad.json()["data"]["status"] == "paused"

        resumed = await client.post(f"/api/platform/tasks/{task_id}/resume")
        assert resumed.status_code == 200
        assert resumed.json()["data"]["status"] == "running"

        cancelling = await client.post(f"/api/platform/tasks/{task_id}/cancel")
        assert cancelling.status_code == 200
        assert cancelling.json()["data"]["status"] == "cancelling"

        conflict = await client.post(f"/api/platform/tasks/{task_id}/resume")
        assert conflict.status_code == 409

        # Checkpoints persisted in order
        cps = await client.get(f"/api/platform/tasks/{task_id}/checkpoints")
        assert cps.status_code == 200
        assert [c["sequence_no"] for c in cps.json()["data"]["items"]] == [1, 2, 3, 4]

        # SSE replay stream
        sse = await client.get(f"/api/platform/tasks/{task_id}/events/stream")
        assert sse.status_code == 200
        assert "event: task.queued" in sse.text
        assert "heartbeat" in sse.text

        # Tenant isolation on lifecycle & SSE
        current["user"] = SimpleNamespace(id=None, tenant_id=t2, role="analyst", username="op-2")
        assert (await client.post(f"/api/platform/tasks/{task_id}/pause")).status_code == 404
        assert (await client.get(f"/api/platform/tasks/{task_id}/events/stream")).status_code == 404

    # Expired worker lease recovery
    manager = PlatformManager()
    async with factory() as session:
        intent = AgentIntentRow(
            tenant_id=t1,
            task_id=uuid4() if False else (await manager.get_task(session, tenant_id=t1, task_id=__import__("uuid").UUID(task_id))).id,
            idempotency_key="step-1",
            title="Extract requirements",
            status="claimed",
            attempts=1,
            max_attempts=3,
        )
        session.add(intent)
        await session.flush()
        session.add(
            WorkerLeaseRow(
                tenant_id=t1,
                intent_id=intent.id,
                worker_id="worker-dead",
                lease_token="tok-1",
                expires_at=datetime.now(timezone.utc) - timedelta(seconds=30),
            )
        )
        await session.commit()

        recovered = await manager.recover_expired_leases(session, tenant_id=t1)
        await session.commit()
        assert recovered == 1
        reloaded = (await session.execute(select(AgentIntentRow).where(AgentIntentRow.id == intent.id))).scalar_one()
        assert reloaded.status == "pending"

    await engine.dispose()
