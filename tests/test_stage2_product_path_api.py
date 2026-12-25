"""Stage 2 end-to-end API test for the SSH incident product path (simulation-only).

Tests the real FastAPI router (`traffic_intel_routes.router`) backed by SQLite:
  replay -> ssh/analyze -> ssh/incidents -> self-approval blocked (403)
  -> unapproved simulate blocked (403) -> separate operator approve
  -> simulate (simulated_blocked, enforcement_executed=False)
  -> rollback (normal) -> audit verify (chain_valid=True, audit_signed=True)
  -> tenant isolation (404 / empty for other tenant).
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

AUDIT_KEY = "stage2-api-test-hmac-key-0123456789abcdef"


def _make_user(username: str, tenant_id, role: str = "admin"):
    return SimpleNamespace(
        id=uuid4(),
        username=username,
        email=f"{username}@example.invalid",
        tenant_id=tenant_id,
        role=role,
        is_active=True,
        permissions=["alerts:read", "cases:write", "admin"],
    )


@pytest.mark.asyncio
async def test_stage2_ssh_incident_product_path_e2e(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PHANTOMNET_CONTAINMENT_AUDIT_HMAC_KEY", AUDIT_KEY)
    monkeypatch.setenv("PHANTOMNET_CONTAINMENT_AUDIT_HMAC_KEY_ID", "stage2-key")

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    tenant_a = uuid4()
    tenant_b = uuid4()
    active_user = {"user": _make_user("analyst-a", tenant_a)}

    app = FastAPI()
    app.include_router(traffic_intel_routes.router)

    async def _override_db():
        async with sessions() as db:
            yield db

    async def _override_user():
        return active_user["user"]

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user

    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://stage2.test") as client:
            # 1. Replay sanitized SSH + Zeek logs as analyst-a (tenant A)
            records = [
                {
                    "timestamp": f"2026-12-25T08:00:0{i}Z",
                    "action": "DENY",
                    "src_ip": "198.51.100.25",
                    "dst_ip": "ssh-prod-sim",
                    "proto": "TCP",
                    "dst_port": 22,
                    "outcome": "ssh_auth_failed",
                }
                for i in range(6)
            ] + [
                {
                    "timestamp": "2026-12-25T08:00:40Z",
                    "action": "ALLOW",
                    "src_ip": "198.51.100.25",
                    "dst_ip": "ssh-prod-sim",
                    "proto": "TCP",
                    "dst_port": 22,
                    "outcome": "ssh_auth_accepted",
                }
            ]
            rep = await client.post(
                "/api/platform/traffic-intelligence/replay",
                json={"source_format": "firewall", "records": records},
            )
            assert rep.status_code == 201, rep.text
            assert rep.json()["data"]["accepted_count"] == 7
            assert rep.json()["data"]["enforcement_enabled"] is False

            # 2. Analyze -> persist critical SSH incident
            ana = await client.post("/api/platform/traffic-intelligence/ssh/analyze")
            assert ana.status_code == 201, ana.text
            ana_data = ana.json()["data"]
            assert ana_data["incident_count"] == 1
            inc = ana_data["items"][0]
            inc_id = inc["incident_id"]
            assert inc["label"] == "ssh_brute_force_then_success"
            assert inc["severity"] == "critical"
            assert inc["approval_state"] == "awaiting_human_approval"
            assert inc["simulated_state"] == "normal"

            # 3. Tenant isolation: tenant B cannot see or mutate tenant A's incident
            active_user["user"] = _make_user("analyst-b", tenant_b)
            lst_b = await client.get("/api/platform/traffic-intelligence/ssh/incidents")
            assert lst_b.status_code == 200
            assert lst_b.json()["data"]["total"] == 0
            aud_b = await client.get(f"/api/platform/traffic-intelligence/ssh/incidents/{inc_id}/audit")
            assert aud_b.status_code == 404

            # 4. Back to analyst-a: self-approval blocked (403) and unapproved simulate blocked (403)
            active_user["user"] = _make_user("analyst-a", tenant_a)
            self_app = await client.post(
                f"/api/platform/traffic-intelligence/ssh/incidents/{inc_id}/review",
                json={"decision": "approve", "reason": "self"},
            )
            assert self_app.status_code == 403
            no_app_sim = await client.post(f"/api/platform/traffic-intelligence/ssh/incidents/{inc_id}/simulate")
            assert no_app_sim.status_code == 403

            # 5. Different operator in tenant A approves -> simulates -> rolls back -> audit valid
            active_user["user"] = _make_user("reviewer-a", tenant_a)
            app_res = await client.post(
                f"/api/platform/traffic-intelligence/ssh/incidents/{inc_id}/review",
                json={"decision": "approve", "reason": "Reviewed supporting event IDs."},
            )
            assert app_res.status_code == 200
            assert app_res.json()["data"]["approval_state"] == "approved"

            sim_res = await client.post(f"/api/platform/traffic-intelligence/ssh/incidents/{inc_id}/simulate")
            assert sim_res.status_code == 200
            assert sim_res.json()["data"]["simulated_state"] == "simulated_blocked"
            assert sim_res.json()["data"]["enforcement_executed"] is False

            rb_res = await client.post(f"/api/platform/traffic-intelligence/ssh/incidents/{inc_id}/rollback")
            assert rb_res.status_code == 200
            assert rb_res.json()["data"]["simulated_state"] == "normal"

            aud = await client.get(f"/api/platform/traffic-intelligence/ssh/incidents/{inc_id}/audit")
            assert aud.status_code == 200
            aud_data = aud.json()["data"]
            assert aud_data["chain_valid"] is True
            assert aud_data["audit_signed"] is True
            assert aud_data["chain_length"] == 4
            assert aud_data["enforcement_executed"] is False
    finally:
        await engine.dispose()
