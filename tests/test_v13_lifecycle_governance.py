"""PhantomNet V1.3 investigation lifecycle & append-only decision governance tests."""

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
from backend_api.shared.database import Base, get_db
from backend_api.soar_engine.aws_security_group_adapter import AwsSecurityGroupContainmentAdapter
from backend_api.soar_engine.endpoint_containment_adapter import EndpointContainmentAdapter
from backend_api.soar_engine.wazuh_active_response_adapter import WazuhActiveResponseContainmentAdapter


def _forbid_live(*args, **kwargs):
    raise AssertionError("Live adapter must never be called during V1.3 tests.")


async def _forbid_live_async(*args, **kwargs):
    raise AssertionError("Live transport must never be called during V1.3 tests.")


def _user(name: str, tid):
    return SimpleNamespace(
        id=uuid4(), username=name, email=f"{name}@example.invalid",
        tenant_id=tid, role="admin", is_active=True,
        permissions=["alerts:read", "cases:write", "admin"],
    )


@pytest.mark.asyncio
async def test_v13_full_lifecycle_reopen_validation_restart_and_tenant_isolation(tmp_path: Path) -> None:
    db_file = tmp_path / "v13_lifecycle.sqlite"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    tid_a, tid_b = uuid4(), uuid4()
    holder = {"user": _user("analyst-1", tid_a)}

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

    with (
        patch.object(EndpointContainmentAdapter, "execute", _forbid_live),
        patch.object(AwsSecurityGroupContainmentAdapter, "execute", _forbid_live),
        patch.object(WazuhActiveResponseContainmentAdapter, "execute", _forbid_live),
        patch.object(KafkaTelemetryReplicationTransport, "deliver", _forbid_live_async),
        patch.object(DisabledTelemetryReplicationTransport, "deliver", _forbid_live_async),
    ):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(sf1)), base_url="http://v13.test") as client:
            rpt_id = (await client.post("/api/platform/traffic-intelligence/v06/analyze")).json()["data"]["report_id"]

            # Invalid jump open -> closed rejected
            assert (
                await client.post(
                    f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/lifecycle",
                    json={"to_state": "closed", "reason": "skip", "review_outcome": "confirmed", "closure_summary": "x"},
                )
            ).status_code == 422

            # open -> investigating (with handoff owner)
            r1 = await client.post(
                f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/lifecycle",
                json={"to_state": "investigating", "reason": "Picked up for offline review", "owner": "tier2-bob"},
            )
            assert r1.status_code == 201, r1.text
            assert r1.json()["data"]["current_state"] == "investigating"
            assert r1.json()["data"]["current_owner"] == "tier2-bob"

            # investigating -> reviewed requires outcome
            assert (
                await client.post(
                    f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/lifecycle",
                    json={"to_state": "reviewed", "reason": "Missing outcome"},
                )
            ).status_code == 422

            r2 = await client.post(
                f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/lifecycle",
                json={"to_state": "reviewed", "reason": "Evidence checked", "review_outcome": "inconclusive", "evidence_refs": ["ev-1"]},
            )
            assert r2.status_code == 201
            assert r2.json()["data"]["current_outcome"] == "inconclusive"

            # reviewed -> closed requires closure_summary
            assert (
                await client.post(
                    f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/lifecycle",
                    json={"to_state": "closed", "reason": "Closing without summary"},
                )
            ).status_code == 422

            r3 = await client.post(
                f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/lifecycle",
                json={"to_state": "closed", "reason": "No rule hit", "closure_summary": "Closed offline as inconclusive; zero enforcement."},
            )
            assert r3.status_code == 201
            assert r3.json()["data"]["current_state"] == "closed"

            # Reopen closed -> investigating without overwriting prior history
            r4 = await client.post(
                f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/lifecycle",
                json={"to_state": "investigating", "reason": "New synthetic evidence arrived", "owner": "tier3-carol"},
            )
            assert r4.status_code == 201
            d4 = r4.json()["data"]
            assert d4["revision_count"] == 4
            assert d4["history"][-1]["is_reopen"] is True
            assert d4["history"][2]["to_state"] == "closed"
            assert d4["enforcement_executed"] is False
    await eng1.dispose()

    # Restart persistence & tenant isolation
    eng2 = create_async_engine(db_url, future=True)
    sf2 = async_sessionmaker(eng2, expire_on_commit=False, class_=AsyncSession)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(sf2)), base_url="http://v13.test") as client:
            persisted = (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/lifecycle")).json()["data"]
            assert persisted["revision_count"] == 4
            assert persisted["current_owner"] == "tier3-carol"

            holder["user"] = _user("other-tenant", tid_b)
            assert (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/lifecycle")).status_code == 404
    finally:
        await eng2.dispose()
