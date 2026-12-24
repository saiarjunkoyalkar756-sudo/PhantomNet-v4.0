"""Phase 5 tests: tenant-scoped DELETE /api/platform/memory/{record_id} and audit event."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.gateway_service.platform_routes import router as platform_router
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.shared.database import Base, ExecutionEventRow, Tenant, get_db


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@pytest.mark.asyncio
async def test_memory_delete_enforces_tenant_isolation_and_audits(tmp_path):
    db_path = tmp_path / "memory_delete.db"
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
        created = await client.post(
            "/api/platform/memory",
            json={"memory_type": "semantic", "title": "Temp Fact", "content": "To be deleted."},
        )
        assert created.status_code == 201
        mem_id = created.json()["data"]["id"]

        # Tenant B cannot delete Tenant A's memory record
        current["user"] = SimpleNamespace(id=None, tenant_id=t2, role="analyst", username="op-2")
        assert (await client.delete(f"/api/platform/memory/{mem_id}")).status_code == 404

        # Tenant A deletes successfully and subsequent GET returns 404
        current["user"] = SimpleNamespace(id=None, tenant_id=t1, role="analyst", username="op-1")
        deleted = await client.delete(f"/api/platform/memory/{mem_id}")
        assert deleted.status_code == 200
        assert deleted.json()["data"]["deleted"] is True
        assert (await client.get(f"/api/platform/memory/{mem_id}")).status_code == 404

    async with factory() as session:
        ev = (
            await session.execute(
                select(ExecutionEventRow).where(
                    ExecutionEventRow.tenant_id == t1,
                    ExecutionEventRow.action == "memory.deleted",
                )
            )
        ).scalar_one()
        assert ev.payload["record_id"] == mem_id

    await engine.dispose()


@pytest.mark.asyncio
async def test_memory_search_route_not_shadowed_and_preserves_crud(tmp_path):
    """GET /api/platform/memory/search must resolve before GET /memory/{record_id}."""
    db_path = tmp_path / "memory_routing.db"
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
        c_a = await client.post(
            "/api/platform/memory",
            json={
                "memory_type": "semantic",
                "title": "PostgreSQL Migration Note",
                "content": "Use alembic upgrade head on clean installs.",
                "tags": ["scope:workspace", "postgres"],
            },
        )
        assert c_a.status_code == 201
        id_a = c_a.json()["data"]["id"]

        c_b = await client.post(
            "/api/platform/memory",
            json={
                "memory_type": "episodic",
                "title": "Temporary Note",
                "content": "Deleted before search verification.",
                "tags": ["scope:task"],
            },
        )
        assert c_b.status_code == 201
        id_b = c_b.json()["data"]["id"]

        # Valid search hits the search handler (not 422 UUID validation)
        s1 = await client.get(
            "/api/platform/memory/search",
            params={"q": "alembic", "memory_type": "semantic", "scope_tag": "scope:workspace", "max_age_days": 30, "limit": 10},
        )
        assert s1.status_code == 200
        body = s1.json()["data"]
        assert body["match_mode"] == "keyword_and_tag"
        assert [item["id"] for item in body["items"]] == [id_a]

        # Invalid search parameters return 422
        assert (await client.get("/api/platform/memory/search", params={"limit": 0})).status_code == 422
        assert (await client.get("/api/platform/memory/search", params={"limit": 500})).status_code == 422
        assert (await client.get("/api/platform/memory/search", params={"max_age_days": 0})).status_code == 422
        assert (await client.get("/api/platform/memory/search", params={"memory_type": "invalid_type"})).status_code == 422

        # Tenant isolation on search and direct GET
        current["user"] = SimpleNamespace(id=None, tenant_id=t2, role="analyst", username="op-2")
        s_other = await client.get("/api/platform/memory/search", params={"q": "alembic"})
        assert s_other.status_code == 200
        assert s_other.json()["data"]["items"] == []
        assert (await client.get(f"/api/platform/memory/{id_a}")).status_code == 404

        # Valid UUID GET and PATCH still work for owner; invalid UUID still returns 422
        current["user"] = SimpleNamespace(id=None, tenant_id=t1, role="analyst", username="op-1")
        g_ok = await client.get(f"/api/platform/memory/{id_a}")
        assert g_ok.status_code == 200
        assert g_ok.json()["data"]["id"] == id_a

        p_ok = await client.patch(f"/api/platform/memory/{id_a}", json={"title": "Updated Migration Note"})
        assert p_ok.status_code == 200
        assert p_ok.json()["data"]["title"] == "Updated Migration Note"

        assert (await client.get("/api/platform/memory/not-a-uuid")).status_code == 422

        # Deleted record is excluded from search
        assert (await client.delete(f"/api/platform/memory/{id_b}")).status_code == 200
        s_after_del = await client.get("/api/platform/memory/search", params={"q": "Temporary"})
        assert s_after_del.status_code == 200
        assert s_after_del.json()["data"]["items"] == []

    await engine.dispose()
