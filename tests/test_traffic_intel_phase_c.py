"""Phase C tests: synthetic Traffic Intelligence engine, API, tenant isolation & agent link."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.gateway_service.traffic_intel_routes import router as traffic_router
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.shared.database import Base, ExecutionEventRow, MemoryRecordRow, Tenant, get_db
from backend_api.traffic_intel.fixtures import generate_synthetic_dataset
from backend_api.traffic_intel.models import SyntheticTrafficEventInput
from backend_api.traffic_intel.pipeline import classify_events, correlate_events, normalize_event


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def test_synthetic_marker_enforced_and_normalization_standardizes():
    with pytest.raises(ValidationError):
        SyntheticTrafficEventInput(
            timestamp="2026-12-24T06:00:00Z",
            source_id="svc-a",
            destination_id="svc-b",
            protocol_label="https",
            is_synthetic=False,  # type: ignore[arg-type]
        )

    tid = uuid4()
    raw = SyntheticTrafficEventInput(
        timestamp="2026-12-24T11:30:00+05:30",
        source_id="  SVC-Web-01  ",
        destination_id="  SVC-Api-01 ",
        protocol_label=" https ",
        event_category="app_request",
        direction="internal",
        is_synthetic=True,
    )
    norm = normalize_event(raw, tenant_id=tid)
    assert norm.timestamp == "2026-12-24T06:00:00Z"
    assert norm.source_id == "svc-web-01"
    assert norm.destination_id == "svc-api-01"
    assert norm.protocol_label == "HTTPS"
    assert norm.is_synthetic is True


def test_pipeline_correlation_and_classification_are_deterministic():
    tid = uuid4()
    raw_events = generate_synthetic_dataset("all")
    norm = [normalize_event(e, tenant_id=tid) for e in raw_events]
    cor1 = correlate_events(norm, window_seconds=300)
    cor2 = correlate_events(norm, window_seconds=300)
    assert [c.model_dump() for c in cor1] == [c.model_dump() for c in cor2]

    cls1, evi1 = classify_events(norm, cor1)
    cls2, evi2 = classify_events(norm, cor2)
    assert [c.model_dump() for c in cls1] == [c.model_dump() for c in cls2]
    assert [e.model_dump() for e in evi1] == [e.model_dump() for e in evi2]

    labels = {c.label for c in cls1}
    assert "repeated_connection_pattern" in labels
    assert "unusual_frequency" in labels
    assert "unexpected_protocol_distribution" in labels
    assert "synthetic_anomaly_scenario" in labels
    assert all(c.is_synthetic is True and c.supporting_event_ids for c in cls1)


@pytest.mark.asyncio
async def test_traffic_intel_api_isolation_pagination_agent_and_reset(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'traffic_c.db'}", echo=False)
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
        # Reject non-synthetic event ingestion
        bad = await client.post(
            "/api/platform/traffic-intelligence/ingest",
            json={
                "events": [
                    {
                        "timestamp": "2026-12-24T06:00:00Z",
                        "source_id": "a",
                        "destination_id": "b",
                        "protocol_label": "HTTPS",
                        "is_synthetic": False,
                    }
                ]
            },
        )
        assert bad.status_code == 422

        # Seed deterministic scenarios for Tenant A
        seeded = await client.post("/api/platform/traffic-intelligence/seed", json={"scenario": "all"})
        assert seeded.status_code == 201
        assert seeded.json()["data"]["seeded_count"] == 20

        # Overview, pagination, and classifications
        ov = await client.get("/api/platform/traffic-intelligence/overview")
        assert ov.status_code == 200
        assert ov.json()["data"]["is_synthetic"] is True
        assert ov.json()["data"]["total_events"] == 20

        page = await client.get("/api/platform/traffic-intelligence/events", params={"limit": 5, "offset": 0})
        assert page.status_code == 200
        assert len(page.json()["data"]["items"]) == 5
        assert page.json()["data"]["total"] == 20

        cls_list = await client.get("/api/platform/traffic-intelligence/classifications")
        assert cls_list.status_code == 200
        first_cls_id = cls_list.json()["data"]["items"][0]["classification_id"]

        # Create agent analysis task linked to classification + evidence + memory
        analyzed = await client.post(
            "/api/platform/traffic-intelligence/analyze",
            json={"classification_id": first_cls_id},
        )
        assert analyzed.status_code == 201
        task_id = analyzed.json()["data"]["task_id"]
        assert analyzed.json()["data"]["is_synthetic"] is True
        assert analyzed.json()["data"]["explanation_source"] == "deterministic_rule_summary"

        status_res = await client.get(f"/api/platform/traffic-intelligence/analyze/{task_id}")
        assert status_res.status_code == 200
        assert status_res.json()["data"]["checkpoint"]["is_synthetic"] is True

        # Tenant B cannot see Tenant A's synthetic events or analysis task
        current["user"] = SimpleNamespace(id=None, tenant_id=t2, role="analyst", username="op-2")
        ov_b = await client.get("/api/platform/traffic-intelligence/overview")
        assert ov_b.status_code == 200
        assert ov_b.json()["data"]["total_events"] == 0
        assert (await client.get(f"/api/platform/traffic-intelligence/analyze/{task_id}")).status_code == 404

        # Tenant A resets synthetic demo data; immutable execution_events and memory remain
        current["user"] = SimpleNamespace(id=None, tenant_id=t1, role="analyst", username="op-1")
        rst = await client.post("/api/platform/traffic-intelligence/reset")
        assert rst.status_code == 200
        assert rst.json()["data"]["removed_count"] == 20
        assert (await client.get("/api/platform/traffic-intelligence/overview")).json()["data"]["total_events"] == 0

    async with factory() as session:
        evs = (
            await session.execute(
                select(ExecutionEventRow).where(
                    ExecutionEventRow.tenant_id == t1,
                    ExecutionEventRow.action.in_(
                        ["traffic_intel.synthetic_ingested", "traffic_intel.analysis_created", "traffic_intel.synthetic_reset"]
                    ),
                )
            )
        ).scalars().all()
        assert len(evs) == 3
        mems = (
            await session.execute(select(MemoryRecordRow).where(MemoryRecordRow.tenant_id == t1))
        ).scalars().all()
        assert len(mems) == 1

    await engine.dispose()
