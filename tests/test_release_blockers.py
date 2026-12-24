"""Release blocker regression tests:
- Phase 2: Conditional Neo4j secret loading (only required when PHANTOMNET_GRAPH_BACKEND=neo4j).
- Phase 3: Saved AgentDefinition snapshot integrated into task creation and AutonomousPlanner.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.gateway_service.platform_routes import router as platform_router
from backend_api.gateway_service.studio_routes import router as studio_router
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.runtime.manager import PlatformManager
from backend_api.runtime.planner import AutonomousPlanner
from backend_api.shared.database import Base, ExecutionEventRow, TaskSessionRow, Tenant, get_db


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def _load_neo4j_helper():
    """Evaluate load_neo4j_password_if_required directly from main.py without side effects."""
    import ast
    from pathlib import Path

    main_path = Path(__file__).resolve().parent.parent / "backend_api" / "gateway_service" / "main.py"
    source = main_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    func_node = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "load_neo4j_password_if_required"
    )
    mod = ast.Module(body=[func_node], type_ignores=[])
    ns: dict = {}
    import os
    from backend_api.shared.secret_manager import get_secret

    ns["os"] = os
    ns["get_secret"] = get_secret
    exec(compile(mod, str(main_path), "exec"), ns)
    return ns["load_neo4j_password_if_required"]


def test_phase2_postgres_backend_starts_without_neo4j_secret(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("PHANTOMNET_GRAPH_BACKEND", "postgres")
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    fn = _load_neo4j_helper()
    assert fn() is None


def test_phase2_default_backend_starts_without_neo4j_secret(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("PHANTOMNET_GRAPH_BACKEND", raising=False)
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    fn = _load_neo4j_helper()
    assert fn() is None


def test_phase2_neo4j_backend_requires_secret_without_leaking(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("PHANTOMNET_GRAPH_BACKEND", "neo4j")
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    fn = _load_neo4j_helper()
    with pytest.raises((RuntimeError, ValueError)) as exc_info:
        fn()
    msg = str(exc_info.value)
    assert "NEO4J_PASSWORD" in msg


def test_phase2_neo4j_backend_accepts_valid_secret(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("PHANTOMNET_GRAPH_BACKEND", "neo4j")
    secret_val = "UnitTest_Strong_Neo4j_Pass_!987654"
    monkeypatch.setenv("NEO4J_PASSWORD", secret_val)
    fn = _load_neo4j_helper()
    assert fn() == secret_val


class _RecordingLlmClient:
    """Deterministic mock LLM client capturing system/user prompts and model info."""

    def __init__(self, provider: str = "openai", model: str = "gpt-4o-mini") -> None:
        self.provider = provider
        self.model = model
        self.configured = True
        self.calls: list[dict[str, str]] = []

    def complete_json(self, *, system_prompt: str, user_prompt: str) -> dict:
        self.calls.append({"system_prompt": system_prompt, "user_prompt": user_prompt})
        return {
            "complete": False,
            "summary": "Deterministic mock plan generated.",
            "intents": [
                {
                    "idempotency_key": "mock-step-1",
                    "intent_type": "summarize",
                    "title": "Summarize synthetic input",
                    "objective": "Summarize the provided synthetic document.",
                    "priority": 10,
                    "depends_on": [],
                    "input_payload": {},
                }
            ],
        }


@pytest.mark.asyncio
async def test_phase3_agent_snapshot_runtime_integration_versioning_and_isolation(tmp_path):
    db_path = tmp_path / "release_blockers.db"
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
    app.include_router(studio_router)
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
        # 1. Create Tenant A agent v1 with unique instructions & provider/model
        unique_v1 = "UNIQUE-AGENT-RULE-ALPHA-101: Always output bullet points."
        create_agent = await client.post(
            "/api/platform/agents",
            json={
                "name": "Alpha Summarizer",
                "description": "Synthetic doc summarizer",
                "category": "research",
                "system_instructions": unique_v1,
                "model_provider": "openai",
                "model_name": "gpt-4o-mini",
            },
        )
        assert create_agent.status_code == 201
        agent_id = create_agent.json()["data"]["id"]
        assert create_agent.json()["data"]["current_version"] == 1

        # 2. Create Task 1 linked to agent v1
        create_task_1 = await client.post(
            "/api/platform/tasks",
            json={
                "title": "Summarize synthetic Q4 note",
                "agent_id": agent_id,
                "summary": "Synthetic note about platform alpha readiness.",
            },
        )
        assert create_task_1.status_code == 201
        task_1_id = UUID(create_task_1.json()["data"]["id"])

        # 3. Verify planner receives v1 instructions & records agent metadata in planner.started
        mock_llm = _RecordingLlmClient(provider="openai", model="gpt-4o-mini")
        planner = AutonomousPlanner(llm_client=mock_llm)
        manager = PlatformManager()
        async with factory() as session:
            task_1 = (
                await session.execute(
                    select(TaskSessionRow).where(TaskSessionRow.id == task_1_id, TaskSessionRow.tenant_id == t1)
                )
            ).scalar_one()
            assert task_1.checkpoint["agent_snapshot"]["version_number"] == 1
            assert task_1.checkpoint["agent_snapshot"]["system_instructions"] == unique_v1

            await planner.plan_next(session, tenant_id=t1, task=task_1)
            # Save a checkpoint and ensure agent_snapshot is preserved across lifecycle transitions
            await manager.save_checkpoint(
                session, tenant_id=t1, task=task_1, state_snapshot={"phase": "planned"}
            )
            await session.commit()

        assert len(mock_llm.calls) == 1
        assert unique_v1 in mock_llm.calls[0]["system_prompt"]

        async with factory() as session:
            ev = (
                await session.execute(
                    select(ExecutionEventRow).where(
                        ExecutionEventRow.tenant_id == t1,
                        ExecutionEventRow.task_id == task_1_id,
                        ExecutionEventRow.action == "planner.started",
                    )
                )
            ).scalar_one()
            assert ev.payload["agent_id"] == agent_id
            assert ev.payload["agent_version"] == 1
            assert ev.payload["model_provider"] == "openai"
            assert ev.payload["model_name"] == "gpt-4o-mini"

            task_1_after = (
                await session.execute(
                    select(TaskSessionRow).where(TaskSessionRow.id == task_1_id, TaskSessionRow.tenant_id == t1)
                )
            ).scalar_one()
            assert task_1_after.checkpoint["agent_snapshot"]["version_number"] == 1
            assert task_1_after.checkpoint["phase"] == "planned"

        # 4. Update agent to v2 with new instructions
        unique_v2 = "UNIQUE-AGENT-RULE-BETA-202: Always output markdown tables."
        upd = await client.patch(
            f"/api/platform/agents/{agent_id}",
            json={
                "system_instructions": unique_v2,
                "model_provider": "gemini",
                "model_name": "gemini-2.5-flash",
                "change_summary": "Switch to v2 table format",
            },
        )
        assert upd.status_code == 200
        assert upd.json()["data"]["current_version"] == 2

        # 5. Verify Task 1 snapshot did NOT change unexpectedly
        async with factory() as session:
            task_1_recheck = (
                await session.execute(
                    select(TaskSessionRow).where(TaskSessionRow.id == task_1_id, TaskSessionRow.tenant_id == t1)
                )
            ).scalar_one()
            assert task_1_recheck.checkpoint["agent_snapshot"]["version_number"] == 1
            assert task_1_recheck.checkpoint["agent_snapshot"]["system_instructions"] == unique_v1

        # 6. Create Task 2 and verify it receives v2 snapshot
        create_task_2 = await client.post(
            "/api/platform/tasks",
            json={"title": "Second synthetic task", "agent_id": agent_id, "summary": "Table output test."},
        )
        assert create_task_2.status_code == 201
        task_2_id = UUID(create_task_2.json()["data"]["id"])
        async with factory() as session:
            task_2 = (
                await session.execute(
                    select(TaskSessionRow).where(TaskSessionRow.id == task_2_id, TaskSessionRow.tenant_id == t1)
                )
            ).scalar_one()
            assert task_2.checkpoint["agent_snapshot"]["version_number"] == 2
            assert task_2.checkpoint["agent_snapshot"]["system_instructions"] == unique_v2
            assert task_2.checkpoint["agent_snapshot"]["model_provider"] == "gemini"
            assert task_2.checkpoint["agent_snapshot"]["model_name"] == "gemini-2.5-flash"

        # 7. Verify Tenant B cannot assign Tenant A's agent (404)
        current["user"] = SimpleNamespace(id=None, tenant_id=t2, role="analyst", username="op-2")
        cross_tenant = await client.post(
            "/api/platform/tasks",
            json={"title": "Unauthorized cross-tenant task", "agent_id": agent_id},
        )
        assert cross_tenant.status_code == 404

        # 8. Verify archived agent cannot start new tasks (409)
        current["user"] = SimpleNamespace(id=None, tenant_id=t1, role="analyst", username="op-1")
        arch = await client.delete(f"/api/platform/agents/{agent_id}")
        assert arch.status_code == 200
        archived_task = await client.post(
            "/api/platform/tasks",
            json={"title": "Task on archived agent", "agent_id": agent_id},
        )
        assert archived_task.status_code == 409

    await engine.dispose()


@pytest.mark.asyncio
async def test_blacklist_middleware_skips_health_endpoints_and_enforces_protected_routes():
    """Verify /health, /ready, and /metrics bypass DB blacklist queries, while other routes enforce them."""
    import ast
    from pathlib import Path
    from fastapi.responses import JSONResponse

    main_path = Path(__file__).resolve().parent.parent / "backend_api" / "gateway_service" / "main.py"
    source = main_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    mw_node = next(
        n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "blacklist_middleware"
    )
    mw_node.decorator_list = []

    class _FailIfCalledSession:
        def __call__(self):
            raise AssertionError("blacklist_middleware must not query DB for health/ready/metrics endpoints")

    class _BlockedSession:
        def query(self, _model):
            return self

        def filter(self, _expr):
            return self

        def first(self):
            return object()

        def close(self):
            pass

    class _DummyModel:
        ip_address = "ip"

    class _DummyLogger:
        def warning(self, *_a, **_kw):
            pass

    app_ns: dict = {
        "Request": object,
        "BAD_USER_AGENTS": ["sqlmap"],
        "JSONResponse": JSONResponse,
        "SessionLocal": _FailIfCalledSession(),
        "BlacklistedIP": _DummyModel,
        "logger": _DummyLogger(),
    }
    exec(compile(ast.Module(body=[mw_node], type_ignores=[]), str(main_path), "exec"), app_ns)
    middleware = app_ns["blacklist_middleware"]

    async def call_next(_req):
        return JSONResponse(status_code=200, content={"ok": True})

    for path in ("/health", "/ready", "/metrics"):
        req = SimpleNamespace(
            url=SimpleNamespace(path=path),
            client=SimpleNamespace(host="127.0.0.1"),
            headers={"user-agent": "kube-probe/1.0"},
        )
        resp = await middleware(req, call_next)
        assert resp.status_code == 200

    # Protected route still enforces IP blacklist check
    app_ns["SessionLocal"] = lambda: _BlockedSession()
    protected_req = SimpleNamespace(
        url=SimpleNamespace(path="/api/platform/agents"),
        client=SimpleNamespace(host="203.0.113.10"),
        headers={"user-agent": "Mozilla/5.0"},
    )
    blocked = await middleware(protected_req, call_next)
    assert blocked.status_code == 403


def test_runtime_posture_recognizes_postgres_graph_backend():
    from backend_api.shared.runtime_posture import assess_runtime_posture

    pg_ready = assess_runtime_posture(
        safe_mode=False,
        environment={
            "ENVIRONMENT": "development",
            "PHANTOMNET_GRAPH_BACKEND": "postgres",
            "DATABASE_URL": "postgresql+asyncpg://user:pass@postgres:5432/db",
        },
    )
    assert pg_ready["controls"]["graph_backend"]["status"] == "ready"
    assert pg_ready["controls"]["graph_backend"]["backend"] == "postgres"
    assert "graph_backend" not in pg_ready["blocking_controls"]

    pg_missing_url = assess_runtime_posture(
        safe_mode=False,
        environment={
            "ENVIRONMENT": "development",
            "PHANTOMNET_GRAPH_BACKEND": "postgres",
            "DATABASE_URL": "",
        },
    )
    assert pg_missing_url["controls"]["graph_backend"]["status"] == "not_ready"
    assert pg_missing_url["controls"]["graph_backend"]["reason"] == "missing_database_url"

    unsupported = assess_runtime_posture(
        safe_mode=False,
        environment={"ENVIRONMENT": "development", "PHANTOMNET_GRAPH_BACKEND": "invalid_store"},
    )
    assert unsupported["controls"]["graph_backend"]["status"] == "not_ready"
    assert unsupported["controls"]["graph_backend"]["reason"] == "unsupported_graph_backend"


@pytest.mark.asyncio
async def test_first_admin_bootstrap_security_and_normal_registration(tmp_path, monkeypatch):
    from backend_api.iam_service.api import DEFAULT_TENANT_ID, router as iam_router
    from backend_api.shared.database import User

    db_path = tmp_path / "bootstrap_admin.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
    event.listen(engine.sync_engine, "connect", _enable_sqlite_fk)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        session.add(Tenant(id=DEFAULT_TENANT_ID, name="default"))
        await session.commit()

    app = FastAPI()
    app.include_router(iam_router)

    async def override_get_db():
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Disabled when PHANTOMNET_BOOTSTRAP_TOKEN is unset
        monkeypatch.delenv("PHANTOMNET_BOOTSTRAP_TOKEN", raising=False)
        r_disabled = await client.post(
            "/api/auth/bootstrap-admin",
            json={"username": "firstadmin", "password": "StrongPassword!123"},
        )
        assert r_disabled.status_code == 403
        assert r_disabled.json()["error"]["code"] == "BOOTSTRAP_DISABLED"

        # 2. Normal registration always assigns role='user'
        r_user = await client.post(
            "/api/auth/register",
            json={"username": "ordinary_user", "password": "StrongPassword!123"},
        )
        assert r_user.status_code == 200
        assert r_user.json()["data"]["user"]["role"] == "user"

        # 3. Wrong bootstrap token rejected without creating admin
        monkeypatch.setenv("PHANTOMNET_BOOTSTRAP_TOKEN", "BootstrapSecret_Alpha_2026!")
        r_bad = await client.post(
            "/api/auth/bootstrap-admin",
            headers={"X-Bootstrap-Token": "wrong-token-value"},
            json={"username": "attacker", "password": "StrongPassword!123"},
        )
        assert r_bad.status_code == 403
        assert r_bad.json()["error"]["code"] == "INVALID_BOOTSTRAP_TOKEN"

        # 4. Valid bootstrap token creates the first admin
        r_ok = await client.post(
            "/api/auth/bootstrap-admin",
            headers={"X-Bootstrap-Token": "BootstrapSecret_Alpha_2026!"},
            json={"username": "firstadmin", "password": "StrongPassword!123"},
        )
        assert r_ok.status_code == 201
        assert r_ok.json()["data"]["user"]["role"] == "admin"
        assert "BootstrapSecret_Alpha_2026!" not in r_ok.text

        # 5. Repeated bootstrap attempt fails once an admin exists
        r_repeat = await client.post(
            "/api/auth/bootstrap-admin",
            headers={"X-Bootstrap-Token": "BootstrapSecret_Alpha_2026!"},
            json={"username": "secondadmin", "password": "StrongPassword!123"},
        )
        assert r_repeat.status_code == 409
        assert r_repeat.json()["error"]["code"] == "ADMIN_ALREADY_EXISTS"

        async with factory() as session:
            roles = (await session.execute(select(User.username, User.role))).all()
            assert dict(roles) == {"ordinary_user": "user", "firstadmin": "admin"}

    await engine.dispose()
