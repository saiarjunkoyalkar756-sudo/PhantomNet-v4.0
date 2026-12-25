"""PhantomNet V1.2 intelligence-quality & analyst-review workflow tests."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.correlation_engine.telemetry_replication import (
    DisabledTelemetryReplicationTransport,
    KafkaTelemetryReplicationTransport,
)
from backend_api.gateway_service import traffic_intel_routes
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.runtime.v06_decision_quality import run_v06_decision_quality
from backend_api.shared.database import Base, get_db
from backend_api.soar_engine.aws_security_group_adapter import AwsSecurityGroupContainmentAdapter
from backend_api.soar_engine.endpoint_containment_adapter import EndpointContainmentAdapter
from backend_api.soar_engine.wazuh_active_response_adapter import WazuhActiveResponseContainmentAdapter
from backend_api.traffic_intel.models import NormalizedTrafficEvent


def _forbid_live(*args, **kwargs):
    raise AssertionError("Live adapter must never be called during V1.2 tests.")


async def _forbid_live_async(*args, **kwargs):
    raise AssertionError("Live transport must never be called during V1.2 tests.")


def _user(name: str, tid):
    return SimpleNamespace(
        id=uuid4(), username=name, email=f"{name}@example.invalid",
        tenant_id=tid, role="admin", is_active=True,
        permissions=["alerts:read", "cases:write", "admin"],
    )


@pytest.mark.asyncio
async def test_v12_intelligence_quality_fields_and_calibration_disclosure() -> None:
    tid = uuid4()
    evs = [
        NormalizedTrafficEvent(
            event_id=f"v12-{i}", tenant_id=tid, timestamp=f"2026-12-26T12:00:0{i}Z",
            source_id="203.0.113.50", destination_id="h-v12", protocol_label="TCP",
            event_category="connection", direction="inbound",
            metadata={"outcome": "ssh_auth_failed", "dest_port": 22},
            is_synthetic=True, provenance="offline_replay:auth", scenario="v12",
        )
        for i in range(6)
    ] + [
        NormalizedTrafficEvent(
            event_id="v12-z", tenant_id=tid, timestamp="2026-12-26T12:00:10Z",
            source_id="203.0.113.50", destination_id="h-v12", protocol_label="TCP",
            event_category="connection", direction="inbound",
            metadata={"service": "ssh", "dest_port": 22},
            is_synthetic=True, provenance="offline_replay:zeek", scenario="v12",
        )
    ]

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    try:
        with (
            patch.object(EndpointContainmentAdapter, "execute", _forbid_live),
            patch.object(AwsSecurityGroupContainmentAdapter, "execute", _forbid_live),
            patch.object(WazuhActiveResponseContainmentAdapter, "execute", _forbid_live),
            patch.object(KafkaTelemetryReplicationTransport, "deliver", _forbid_live_async),
            patch.object(DisabledTelemetryReplicationTransport, "deliver", _forbid_live_async),
        ):
            async with sessions() as db:
                rpt = await run_v06_decision_quality(db, tenant_id=tid, events=evs)

        assert 0.0 < rpt["evidence_completeness"]["score"] <= 1.0
        assert rpt["evidence_completeness"]["components"]["multi_source_corroboration"] == 1.0
        assert rpt["correlation_explanations"]
        assert rpt["claim_traceability"]
        assert rpt["confidence_calibration"]["calibrated_on_real_telemetry"] is False
        assert rpt["enforcement_enabled"] is False
        assert rpt["enforcement_executed"] is False
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_v12_analyst_notes_persistence_validation_and_tenant_isolation(tmp_path: Path) -> None:
    db_file = tmp_path / "v12_notes.sqlite"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    tid_a, tid_b = uuid4(), uuid4()
    holder = {"user": _user("v12-a", tid_a)}

    def _app(sf):
        app = FastAPI()
        app.include_router(traffic_intel_routes.router)

        async def _db():
            async with sf() as db:
                yield db

        async def _usr():
            return holder["user"]

        app.dependency_overrides[get_db] = _db
        app.dependency_overrides[get_current_user] = _usr
        return app

    eng1 = create_async_engine(db_url, future=True)
    async with eng1.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf1 = async_sessionmaker(eng1, expire_on_commit=False, class_=AsyncSession)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(sf1)), base_url="http://v12.test") as client:
        rpt_id = (await client.post("/api/platform/traffic-intelligence/v06/analyze")).json()["data"]["report_id"]
        bad_status = await client.post(
            f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/notes",
            json={"note": "Check me", "review_status": "invalid_status"},
        )
        assert bad_status.status_code == 422

        created = await client.post(
            f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/notes",
            json={"note": "Confirmed offline benign replay.", "review_status": "verified_offline"},
        )
        assert created.status_code == 201, created.text
        assert created.json()["data"]["enforcement_executed"] is False
    await eng1.dispose()

    eng2 = create_async_engine(db_url, future=True)
    sf2 = async_sessionmaker(eng2, expire_on_commit=False, class_=AsyncSession)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(sf2)), base_url="http://v12.test") as client:
            listed = await client.get(f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/notes")
            assert listed.status_code == 200
            assert listed.json()["data"]["total"] == 1
            assert listed.json()["data"]["items"][0]["review_status"] == "verified_offline"

            holder["user"] = _user("v12-b", tid_b)
            assert (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/notes")).status_code == 404
            assert (
                await client.post(
                    f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/notes",
                    json={"note": "Cross-tenant attempt", "review_status": "escalated"},
                )
            ).status_code == 404
    finally:
        await eng2.dispose()
