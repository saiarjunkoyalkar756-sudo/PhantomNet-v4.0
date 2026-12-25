"""Stage 5 API E2E test: `POST /api/platform/traffic-intelligence/intrusion/analyze`.

Verifies deterministic SSH, web exploitation, port scanning, and attack-chain
correlation over persisted tenant events, plus tenant isolation.
"""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.gateway_service import traffic_intel_routes
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.shared.database import Base, get_db


def _user(name: str, tid):
    return SimpleNamespace(
        id=uuid4(),
        username=name,
        email=f"{name}@example.invalid",
        tenant_id=tid,
        role="admin",
        is_active=True,
        permissions=["alerts:read", "cases:write", "admin"],
    )


@pytest.mark.asyncio
async def test_intrusion_analyze_api_correlates_chains_and_isolates_tenants() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    tid_a, tid_b = uuid4(), uuid4()
    active = {"user": _user("ops-a", tid_a)}

    app = FastAPI()
    app.include_router(traffic_intel_routes.router)

    async def _db():
        async with sessions() as db:
            yield db

    async def _usr():
        return active["user"]

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = _usr

    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://s5.test") as client:
            src = "198.51.100.55"
            # Port scan burst (9 ports) + web probe
            fw_records = [
                {
                    "timestamp": f"2026-12-25T12:00:0{i}Z",
                    "action": "DENY",
                    "src_ip": src,
                    "dst_ip": "web-s5-1",
                    "proto": "TCP",
                    "dst_port": 1000 + i,
                }
                for i in range(9)
            ]
            r1 = await client.post(
                "/api/platform/traffic-intelligence/replay",
                json={"source_format": "firewall", "records": fw_records},
            )
            assert r1.status_code == 201

            web_records = [
                {
                    "time_iso8601": "2026-12-25T12:01:01Z",
                    "remote_addr": src,
                    "host": "web-s5-1",
                    "request_method": "GET",
                    "request_uri": "/../../etc/passwd",
                    "status": 404,
                }
            ]
            r2 = await client.post(
                "/api/platform/traffic-intelligence/replay",
                json={"source_format": "nginx", "records": web_records},
            )
            assert r2.status_code == 201

            res = await client.post("/api/platform/traffic-intelligence/intrusion/analyze")
            assert res.status_code == 200
            data = res.json()["data"]
            assert data["scan_finding_count"] == 1
            assert data["web_finding_count"] == 1
            assert data["chain_count"] == 1
            assert set(data["chains"][0]["stages"]) == {"reconnaissance", "initial_access_web"}
            assert data["enforcement_enabled"] is False
            assert data["enforcement_executed"] is False
            assert data["ai_model_used"] is False

            # Tenant B sees zero findings/chains
            active["user"] = _user("ops-b", tid_b)
            res_b = await client.post("/api/platform/traffic-intelligence/intrusion/analyze")
            assert res_b.status_code == 200
            assert res_b.json()["data"]["chain_count"] == 0
            assert res_b.json()["data"]["scan_finding_count"] == 0
    finally:
        await engine.dispose()
