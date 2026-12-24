"""Phase H evidence integration tests: telemetry events and detection findings in Evidence Explorer with tenant isolation."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.evidence_explorer.service import EVIDENCE_TYPES, search_evidence, get_evidence_detail, get_evidence_graph
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.shared.database import Base, Tenant, get_db
from backend_api.telemetry.service import ingest_telemetry_batch
from backend_api.detection.service import run_detection_for_tenant


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@pytest.mark.asyncio
async def test_evidence_explorer_telemetry_and_detection_tenant_isolation(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'ev_h.db'}", echo=False)
    event.listen(engine.sync_engine, "connect", _enable_sqlite_fk)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    t1, t2 = uuid4(), uuid4()
    async with factory() as session:
        session.add(Tenant(id=t1, name=f"t1-{t1.hex[:6]}"))
        session.add(Tenant(id=t2, name=f"t2-{t2.hex[:6]}"))
        await session.commit()

    # Ingest telemetry and run detection for tenant 1
    async with factory() as session:
        await ingest_telemetry_batch(
            session,
            tenant_id=t1,
            raw_events=[
                {
                    "timestamp": f"2026-12-24T08:00:0{i}Z",
                    "provider_id": "fixture-synthetic-provider",
                    "source_id": "sim-client-1",
                    "destination_id": "sim-api-1",
                    "protocol_label": "HTTPS",
                    "event_category": "connection",
                    "direction": "inbound",
                    "data_origin": "synthetic",
                    "provenance": "test:ev_h",
                }
                for i in range(5)
            ],
            actor="test",
        )
        await session.commit()
        await run_detection_for_tenant(session, tenant_id=t1, actor="test")
        await session.commit()

    # Verify tenant 1 has telemetry and detection evidence
    async with factory() as session:
        items, total = await search_evidence(session, tenant_id=t1, evidence_type="telemetry_event")
        assert total > 0
        tel_eid = items[0]["evidence_id"]
        assert tel_eid.startswith("telemetry_event:")

        items2, total2 = await search_evidence(session, tenant_id=t1, evidence_type="detection_finding")
        assert total2 > 0
        det_eid = items2[0]["evidence_id"]
        assert det_eid.startswith("detection_finding:")

        # Verify detail and provenance accessible
        detail = await get_evidence_detail(session, tenant_id=t1, evidence_id=tel_eid)
        assert detail is not None
        assert detail["item"]["evidence_type"] == "telemetry_event"

        detail2 = await get_evidence_detail(session, tenant_id=t1, evidence_id=det_eid)
        assert detail2 is not None
        assert detail2["item"]["evidence_type"] == "detection_finding"

        # Verify graph includes these
        graph = await get_evidence_graph(session, tenant_id=t1)
        node_types = {n["type"] for n in graph["nodes"]}
        assert "telemetry_event" in node_types
        assert "detection_finding" in node_types

    # Verify tenant 2 cannot see tenant 1's evidence
    async with factory() as session:
        items, total = await search_evidence(session, tenant_id=t2, evidence_type="telemetry_event")
        assert total == 0
        items2, total2 = await search_evidence(session, tenant_id=t2, evidence_type="detection_finding")
        assert total2 == 0

        # Cannot retrieve by ID
        detail = await get_evidence_detail(session, tenant_id=t2, evidence_id=tel_eid)
        assert detail is None
        detail2 = await get_evidence_detail(session, tenant_id=t2, evidence_id=det_eid)
        assert detail2 is None

    await engine.dispose()


@pytest.mark.asyncio
async def test_evidence_types_include_phase_h():
    assert "telemetry_event" in EVIDENCE_TYPES
    assert "detection_finding" in EVIDENCE_TYPES
    # Existing types preserved
    assert "synthetic_event" in EVIDENCE_TYPES
    assert "agent_task" in EVIDENCE_TYPES
    assert "execution_event" in EVIDENCE_TYPES
    assert "memory_record" in EVIDENCE_TYPES
    assert "human_interaction" in EVIDENCE_TYPES
    assert "correlation" in EVIDENCE_TYPES
    assert "classification" in EVIDENCE_TYPES
