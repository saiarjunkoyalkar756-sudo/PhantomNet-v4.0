"""Phase D tests: Unified Evidence Explorer projection, graph, provenance & tenant isolation."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.gateway_service.evidence_routes import router as evidence_router
from backend_api.gateway_service.traffic_intel_routes import router as traffic_router
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.shared.database import Base, Tenant, get_db


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@pytest.mark.asyncio
async def test_evidence_explorer_links_traffic_tasks_memory_and_isolates_tenants(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'evidence_d.db'}", echo=False)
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
    app.include_router(traffic_router)
    app.include_router(evidence_router)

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
        # Seed synthetic traffic and create an analysis task (which also creates memory & execution event)
        assert (await client.post("/api/platform/traffic-intelligence/seed", json={"scenario": "all"})).status_code == 201
        cls_list = (await client.get("/api/platform/traffic-intelligence/classifications")).json()["data"]["items"]
        cls_id = cls_list[0]["classification_id"]
        analyzed = await client.post("/api/platform/traffic-intelligence/analyze", json={"classification_id": cls_id})
        assert analyzed.status_code == 201
        task_id = analyzed.json()["data"]["task_id"]

        # Overview
        ov = await client.get("/api/platform/evidence/overview")
        assert ov.status_code == 200
        ov_data = ov.json()["data"]
        assert ov_data["total_evidence"] > 0
        assert ov_data["by_category"]["synthetic_event"] == 20
        assert ov_data["by_category"]["agent_task"] == 1
        assert ov_data["by_category"]["memory_record"] == 1

        # Static search route not shadowed; validation works
        bad_type = await client.get("/api/platform/evidence/search", params={"evidence_type": "unknown"})
        assert bad_type.status_code == 422

        task_search = await client.get("/api/platform/evidence/search", params={"evidence_type": "agent_task", "limit": 10})
        assert task_search.status_code == 200
        assert task_search.json()["data"]["total"] == 1

        # Detail, related, provenance
        task_eid = f"agent_task:{task_id}"
        detail = await client.get(f"/api/platform/evidence/{task_eid}")
        assert detail.status_code == 200
        related_types = {r["evidence_type"] for r in detail.json()["data"]["related_items"]}
        assert "classification" in related_types or "synthetic_event" in related_types
        assert "memory_record" in related_types

        prov = await client.get(f"/api/platform/evidence/{task_eid}/provenance")
        assert prov.status_code == 200
        assert prov.json()["data"]["integrity_hash"].startswith("sha256:")

        # Relationship graph & timeline
        gr = await client.get("/api/platform/evidence/graph", params={"focus_id": task_eid})
        assert gr.status_code == 200
        assert gr.json()["data"]["graph_scope"] == "unified_evidence"
        assert len(gr.json()["data"]["nodes"]) >= 2
        assert len(gr.json()["data"]["edges"]) >= 1

        tl = await client.get("/api/platform/evidence/timeline", params={"limit": 10})
        assert tl.status_code == 200
        timestamps = [i["timestamp"] for i in tl.json()["data"]["items"]]
        assert timestamps == sorted(timestamps, reverse=True)

        # Missing evidence returns 404
        assert (await client.get("/api/platform/evidence/agent_task:missing-id")).status_code == 404

        # Tenant isolation
        current["user"] = SimpleNamespace(id=None, tenant_id=t2, role="analyst", username="op-2")
        assert (await client.get("/api/platform/evidence/overview")).json()["data"]["total_evidence"] == 0
        assert (await client.get(f"/api/platform/evidence/{task_eid}")).status_code == 404
        assert (await client.get("/api/platform/evidence/graph")).json()["data"]["nodes"] == []

    await engine.dispose()
