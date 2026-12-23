"""API contract tests for /api/platform generic AI agent endpoints."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.gateway_service.platform_routes import router as platform_router
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.shared.database import Base, Tenant, get_db


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@pytest.fixture()
async def test_env(tmp_path):
    db_path = tmp_path / "platform_api_test.db"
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

    app.dependency_overrides[get_db] = override_get_db
    yield app, t1, t2
    await engine.dispose()


def _make_user(tenant_id, role="analyst", user_id=None, username="operator"):
    return SimpleNamespace(id=user_id, tenant_id=tenant_id, role=role, username=username)


@pytest.mark.asyncio
async def test_unauthenticated_requests_rejected(test_env):
    app, _t1, _t2 = test_env
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/api/platform/overview")
        assert resp.status_code in {401, 403}


@pytest.mark.asyncio
async def test_rbac_viewer_read_only_and_analyst_write(test_env):
    app, t1, _t2 = test_env
    app.dependency_overrides[get_current_user] = lambda: _make_user(t1, role="viewer", username="viewer-1")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        ok = await client.get("/api/platform/overview")
        assert ok.status_code == 200
        assert ok.json()["success"] is True

        denied = await client.post("/api/platform/agent-sessions", json={"title": "blocked"})
        assert denied.status_code == 403

    app.dependency_overrides[get_current_user] = lambda: _make_user(t1, role="analyst", username="analyst-1")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        created = await client.post("/api/platform/agent-sessions", json={"title": "allowed"})
        assert created.status_code == 201
        assert created.json()["data"]["title"] == "allowed"


@pytest.mark.asyncio
async def test_tenant_isolation_crud_pagination_and_no_tenant_override(test_env):
    app, t1, t2 = test_env
    current = {"user": _make_user(t1, role="analyst", username="t1-user")}
    app.dependency_overrides[get_current_user] = lambda: current["user"]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Reject client-supplied tenant_id (extra="forbid")
        bad = await client.post(
            "/api/platform/agent-sessions",
            json={"title": "spoof", "tenant_id": str(t2)},
        )
        assert bad.status_code == 422

        # Create session + task with steps + state + memory + event
        s_resp = await client.post("/api/platform/agent-sessions", json={"title": "Session One"})
        assert s_resp.status_code == 201
        session_id = s_resp.json()["data"]["id"]

        t_resp = await client.post(
            "/api/platform/tasks",
            json={
                "title": "Task One",
                "priority": "high",
                "agent_session_id": session_id,
                "steps": [{"title": "Step A"}, {"title": "Step B"}],
            },
        )
        assert t_resp.status_code == 201
        task_id = t_resp.json()["data"]["id"]
        assert len(t_resp.json()["data"]["steps"]) == 2

        # Pagination
        await client.post("/api/platform/tasks", json={"title": "Task Two"})
        page = await client.get("/api/platform/tasks?limit=1&offset=0")
        assert page.status_code == 200
        assert page.json()["data"]["total"] == 2
        assert len(page.json()["data"]["items"]) == 1

        # Update task & verify step read
        upd = await client.patch(f"/api/platform/tasks/{task_id}", json={"status": "running", "progress": 50})
        assert upd.status_code == 200
        assert upd.json()["data"]["progress"] == 50

        steps = await client.get(f"/api/platform/tasks/{task_id}/steps")
        assert steps.status_code == 200
        step_id = steps.json()["data"]["items"][0]["id"]
        single_step = await client.get(f"/api/platform/tasks/{task_id}/steps/{step_id}")
        assert single_step.status_code == 200

        # Upsert agent state twice -> version increments
        st1 = await client.put(f"/api/platform/agent-sessions/{session_id}/states/cursor", json={"state_value": {"pos": 1}})
        st2 = await client.put(f"/api/platform/agent-sessions/{session_id}/states/cursor", json={"state_value": {"pos": 2}})
        assert st1.json()["data"]["version"] == 1
        assert st2.json()["data"]["version"] == 2

        # Memory create + update
        mem = await client.post(
            "/api/platform/memory",
            json={"memory_type": "semantic", "title": "Fact A", "content": "Details", "tags": ["arch"]},
        )
        assert mem.status_code == 201
        mem_id = mem.json()["data"]["id"]
        mem_upd = await client.patch(f"/api/platform/memory/{mem_id}", json={"title": "Fact A updated"})
        assert mem_upd.status_code == 200
        assert mem_upd.json()["data"]["title"] == "Fact A updated"

        # Workflow graph validation & persistence
        bad_wf = await client.put(
            "/api/platform/workflows/graph",
            json={
                "nodes": [{"node_key": "n1", "label": "Node 1"}],
                "edges": [{"source_node_key": "n1", "target_node_key": "missing"}],
            },
        )
        assert bad_wf.status_code == 400

        ok_wf = await client.put(
            "/api/platform/workflows/graph",
            json={
                "nodes": [
                    {"node_key": "n1", "node_type": "task", "label": "Start", "position_x": 10, "position_y": 20},
                    {"node_key": "n2", "node_type": "agent", "label": "Plan", "position_x": 200, "position_y": 20},
                ],
                "edges": [{"source_node_key": "n1", "target_node_key": "n2", "relation": "assign"}],
            },
        )
        assert ok_wf.status_code == 200
        wf_get = await client.get("/api/platform/workflows/graph")
        assert len(wf_get.json()["data"]["nodes"]) == 2
        assert len(wf_get.json()["data"]["edges"]) == 1

        # Append-only events: no PUT/PATCH/DELETE allowed
        assert (await client.delete("/api/platform/events")).status_code == 405
        assert (await client.patch("/api/platform/events")).status_code == 405
        ev_list = await client.get("/api/platform/events")
        assert ev_list.status_code == 200
        assert len(ev_list.json()["data"]["items"]) >= 3

        # Switch to Tenant 2 -> cannot read or modify Tenant 1 objects
        current["user"] = _make_user(t2, role="analyst", username="t2-user")
        assert (await client.get(f"/api/platform/agent-sessions/{session_id}")).status_code == 404
        assert (await client.get(f"/api/platform/tasks/{task_id}")).status_code == 404
        assert (await client.patch(f"/api/platform/tasks/{task_id}", json={"status": "paused"})).status_code == 404
        assert (await client.get(f"/api/platform/memory/{mem_id}")).status_code == 404
        assert (await client.get("/api/platform/tasks")).json()["data"]["total"] == 0
        assert (await client.get("/api/platform/events")).json()["data"]["items"] == []
        assert (await client.get("/api/platform/workflows/graph")).json()["data"]["nodes"] == []
