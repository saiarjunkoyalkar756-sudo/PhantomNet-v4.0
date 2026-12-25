"""PhantomNet V0.9 product-wide API pagination, tenant isolation, and synthetic acceptance tests."""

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
    raise AssertionError("Live adapter must never be called during V0.9 tests.")


async def _forbid_live_async(*args, **kwargs):
    raise AssertionError("Live transport must never be called during V0.9 tests.")


def _user(name: str, tid):
    return SimpleNamespace(
        id=uuid4(), username=name, email=f"{name}@example.invalid",
        tenant_id=tid, role="admin", is_active=True,
        permissions=["alerts:read", "cases:write", "admin"],
    )


@pytest.mark.asyncio
async def test_v09_v05_v06_pagination_parity_restart_and_tenant_isolation(tmp_path: Path) -> None:
    db_file = tmp_path / "v09_parity.sqlite"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    tid_a, tid_b = uuid4(), uuid4()
    holder = {"user": _user("v09-a", tid_a)}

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
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(sf1)), base_url="http://v09.test") as client:
            for _ in range(3):
                r = await client.post("/api/platform/traffic-intelligence/v06/analyze")
                assert r.status_code == 201
                body = r.json()["data"]
                assert body["enforcement_enabled"] is False
                assert body["enforcement_executed"] is False
                assert body["is_simulated"] is True
                assert body["can_self_approve"] is False
    await eng1.dispose()

    eng2 = create_async_engine(db_url, future=True)
    sf2 = async_sessionmaker(eng2, expire_on_commit=False, class_=AsyncSession)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(sf2)), base_url="http://v09.test") as client:
            v05_p1 = (await client.get("/api/platform/traffic-intelligence/v05/reports?limit=2&offset=0")).json()["data"]
            v05_p2 = (await client.get("/api/platform/traffic-intelligence/v05/reports?limit=2&offset=2")).json()["data"]
            assert len(v05_p1["items"]) == 2 and v05_p1["limit"] == 2 and v05_p1["offset"] == 0
            assert len(v05_p2["items"]) == 1 and v05_p2["offset"] == 2
            assert (await client.get("/api/platform/traffic-intelligence/v05/reports?offset=-1")).status_code == 422

            v06_p1 = (await client.get("/api/platform/traffic-intelligence/v06/reports?limit=2&offset=0")).json()["data"]
            v06_p2 = (await client.get("/api/platform/traffic-intelligence/v06/reports?limit=2&offset=2")).json()["data"]
            assert len(v06_p1["items"]) == 2 and v06_p1["limit"] == 2 and v06_p1["offset"] == 0
            assert len(v06_p2["items"]) == 1 and v06_p2["offset"] == 2

            holder["user"] = _user("v09-b", tid_b)
            assert (await client.get("/api/platform/traffic-intelligence/v05/reports")).json()["data"]["total"] == 0
            assert (await client.get("/api/platform/traffic-intelligence/v06/reports")).json()["data"]["total"] == 0
    finally:
        await eng2.dispose()
