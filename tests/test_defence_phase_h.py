"""Phase H tests: Telemetry Foundation, Detection Engine, Investigations, Response Simulations & Isolation."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.gateway_service.defence_routes import router as defence_router
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.shared.database import Base, ExecutionEventRow, MemoryRecordRow, Tenant, get_db


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@pytest.mark.asyncio
async def test_phase_h_telemetry_detection_investigation_response_and_isolation(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'defence_h.db'}", echo=False)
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
    app.include_router(defence_router)

    async def override_get_db():
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    current = {"user": SimpleNamespace(id=None, tenant_id=t1, role="analyst", username="sec-op-1")}
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: current["user"]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Telemetry providers honestly separate ready synthetic vs unconfigured authorized
        tp = await client.get("/api/platform/defence/telemetry/providers")
        assert tp.status_code == 200
        tp_map = {p["provider_id"]: p for p in tp.json()["data"]["items"]}
        assert tp_map["fixture-synthetic-provider"]["status"] == "ready"
        assert tp_map["webhook-authorized"]["status"] == "not_configured"
        assert tp_map["webhook-authorized"]["configured"] is False

        # 2. Ingest batch with valid events, 1 duplicate, 1 unconfigured provider, 1 malformed
        batch = [
            {
                "timestamp": f"2026-12-24T08:00:0{i}Z",
                "provider_id": "fixture-synthetic-provider",
                "source_id": "sim-client-1",
                "destination_id": "sim-api-1",
                "protocol_label": "HTTPS",
                "event_category": "connection",
                "direction": "inbound",
                "data_origin": "synthetic",
                "provenance": "test:phase_h",
            }
            for i in range(5)
        ]
        # Duplicate of event 0
        batch.append(dict(batch[0]))
        # Unconfigured authorized provider
        batch.append({
            "timestamp": "2026-12-24T08:01:00Z",
            "provider_id": "webhook-authorized",
            "source_id": "x",
            "destination_id": "y",
            "protocol_label": "HTTPS",
        })
        # Malformed event
        batch.append({"bad_field": "nope"})

        ing = await client.post("/api/platform/defence/telemetry/ingest", json={"events": batch})
        assert ing.status_code == 201
        ing_data = ing.json()["data"]
        assert ing_data["accepted_count"] == 5
        assert ing_data["duplicate_count"] == 1
        assert ing_data["rejected_count"] == 2

        # 3. Deterministic detection + duplicate suppression on repeat run
        det1 = await client.post("/api/platform/defence/detection/evaluate")
        assert det1.status_code == 200
        assert det1.json()["data"]["created_findings"] >= 2
        assert det1.json()["data"]["suppressed_duplicates"] == 0

        det2 = await client.post("/api/platform/defence/detection/evaluate")
        assert det2.status_code == 200
        assert det2.json()["data"]["created_findings"] == 0
        assert det2.json()["data"]["suppressed_duplicates"] >= 2

        findings = (await client.get("/api/platform/defence/detection/findings")).json()["data"]["items"]
        fid = findings[0]["finding_id"]
        assert findings[0]["data_origin"] == "synthetic"
        assert findings[0]["supporting_event_ids"]

        # 4. Create AI investigation task linked to finding & memory
        inv = await client.post(f"/api/platform/defence/detection/findings/{fid}/investigate")
        assert inv.status_code == 201
        assert inv.json()["data"]["status"] == "investigating"

        # 5. Response providers all report enforcement_enabled=False; simulate outcome
        rp = await client.get("/api/platform/defence/response/providers")
        assert rp.status_code == 200
        assert rp.json()["data"]["enforcement_enabled"] is False
        assert all(p["enforcement_enabled"] is False for p in rp.json()["data"]["items"])

        sim = await client.post(
            "/api/platform/defence/response/simulate",
            json={
                "provider_id": "simulator-provider",
                "action_type": "simulate_containment",
                "finding_id": fid,
                "evidence_refs": [f"finding:{fid}"],
                "rationale": "Test simulation only.",
            },
        )
        assert sim.status_code == 201
        assert sim.json()["data"]["is_simulated"] is True
        assert sim.json()["data"]["enforcement_executed"] is False
        assert sim.json()["data"]["verification"]["verified"] is False

        # 6. Tenant isolation
        current["user"] = SimpleNamespace(id=None, tenant_id=t2, role="analyst", username="sec-op-2")
        ov_b = (await client.get("/api/platform/defence/overview")).json()["data"]
        assert ov_b["total_telemetry_events"] == 0
        assert ov_b["total_findings"] == 0
        assert ov_b["total_response_simulations"] == 0
        assert (await client.post(f"/api/platform/defence/detection/findings/{fid}/investigate")).status_code == 404

    async with factory() as session:
        evs = (
            await session.execute(
                select(ExecutionEventRow).where(
                    ExecutionEventRow.tenant_id == t1,
                    ExecutionEventRow.action.in_(
                        ["telemetry.batch_ingested", "detection.evaluated", "detection.investigation_created", "response.simulated"]
                    ),
                )
            )
        ).scalars().all()
        assert len(evs) >= 4
        mems = (await session.execute(select(MemoryRecordRow).where(MemoryRecordRow.tenant_id == t1))).scalars().all()
        assert len(mems) == 1

    await engine.dispose()
