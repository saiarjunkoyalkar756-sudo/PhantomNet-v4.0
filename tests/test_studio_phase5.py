"""Phase 5 tests: Agent Studio CRUD, versioning, templates, persistent conversations, playground, RBAC, and tenant isolation."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.gateway_service.studio_routes import router as studio_router
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.shared.database import Base, Tenant, get_db


REPO_ROOT = Path(__file__).resolve().parent.parent


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def test_alembic_head_is_phase5_migration():
    cfg = Config(str(REPO_ROOT / "backend_api" / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "backend_api" / "alembic"))
    script = ScriptDirectory.from_config(cfg)
    assert script.get_revision("c3d4e5f6a7b9").down_revision == "b2c3d4e5f6a8"
    assert script.get_current_head() == "d4e5f6a7b8c0"
    assert script.get_revision("d4e5f6a7b8c0").down_revision == "c3d4e5f6a7b9"


@pytest.mark.asyncio
async def test_agent_studio_full_lifecycle_templates_conversations_playground_and_isolation(tmp_path):
    db_path = tmp_path / "studio_phase5.db"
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
        # 1. Create agent -> v1
        created = await client.post(
            "/api/platform/agents",
            json={
                "name": "Research Helper",
                "description": "Summarizes docs",
                "category": "research",
                "system_instructions": "Be concise.",
                "model_provider": "gemini",
                "model_name": "gemini-2.5-flash",
            },
        )
        assert created.status_code == 201
        agent_id = created.json()["data"]["id"]
        assert created.json()["data"]["current_version"] == 1

        # 2. Edit agent -> v2
        upd = await client.patch(
            f"/api/platform/agents/{agent_id}",
            json={"system_instructions": "Be extra concise.", "change_summary": "Tightened style"},
        )
        assert upd.status_code == 200
        assert upd.json()["data"]["current_version"] == 2

        # 3. Version history & restore v1 -> v3
        vers = await client.get(f"/api/platform/agents/{agent_id}/versions")
        assert vers.status_code == 200
        assert len(vers.json()["data"]["items"]) == 2
        v1_id = next(v["id"] for v in vers.json()["data"]["items"] if v["version_number"] == 1)

        restored = await client.post(f"/api/platform/agents/{agent_id}/restore/{v1_id}")
        assert restored.status_code == 200
        assert restored.json()["data"]["current_version"] == 3
        assert restored.json()["data"]["system_instructions"] == "Be concise."

        # 4. Duplicate agent
        dup = await client.post(f"/api/platform/agents/{agent_id}/duplicate")
        assert dup.status_code == 201
        assert dup.json()["data"]["name"].endswith("(Copy)")

        # 5. Built-in templates + custom private template
        tpls = await client.get("/api/platform/templates")
        assert tpls.status_code == 200
        assert len(tpls.json()["data"]["items"]) == 7

        custom_tpl = await client.post(
            "/api/platform/templates",
            json={"name": "Custom Docs", "category": "writing", "visibility": "private"},
        )
        assert custom_tpl.status_code == 201

        # 6. Persistent conversation + messages
        conv = await client.post("/api/platform/conversations", json={"agent_id": agent_id, "title": "Spec Review"})
        assert conv.status_code == 201
        conv_id = conv.json()["data"]["id"]
        msg = await client.post(f"/api/platform/conversations/{conv_id}/messages", json={"content": "Summarize v1"})
        assert msg.status_code == 201
        msgs = await client.get(f"/api/platform/conversations/{conv_id}/messages")
        assert len(msgs.json()["data"]["items"]) == 1

        # 7. Playground returns honest unconfigured status (never fabricates usage)
        pg = await client.post("/api/platform/playground/test", json={"agent_id": agent_id, "prompt": "Hello"})
        assert pg.status_code == 200
        assert pg.json()["data"]["configured"] is False
        assert pg.json()["data"]["usage"] is None

        # 8. Archive (soft delete)
        arch = await client.delete(f"/api/platform/agents/{agent_id}")
        assert arch.status_code == 200
        assert arch.json()["data"]["status"] == "archived"

        # 9. Cross-tenant isolation & viewer RBAC
        current["user"] = SimpleNamespace(id=None, tenant_id=t2, role="analyst", username="op-2")
        assert (await client.get(f"/api/platform/agents/{agent_id}")).status_code == 404
        assert (await client.get(f"/api/platform/conversations/{conv_id}/messages")).status_code == 404

        current["user"] = SimpleNamespace(id=None, tenant_id=t1, role="viewer", username="v-1")
        assert (await client.post("/api/platform/agents", json={"name": "Blocked"})).status_code == 403

    await engine.dispose()
