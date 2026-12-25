"""PhantomNet V1.4 deterministic analyst copilot & recommendation decision tests."""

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
    raise AssertionError("Live adapter must never be called during V1.4 tests.")


async def _forbid_live_async(*args, **kwargs):
    raise AssertionError("Live transport must never be called during V1.4 tests.")


def _user(name: str, tid):
    return SimpleNamespace(
        id=uuid4(), username=name, email=f"{name}@example.invalid",
        tenant_id=tid, role="admin", is_active=True,
        permissions=["alerts:read", "cases:write", "admin"],
    )


@pytest.mark.asyncio
async def test_v14_copilot_narrative_decisions_restart_and_tenant_isolation(tmp_path: Path) -> None:
    db_file = tmp_path / "v14_copilot.sqlite"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    tid_a, tid_b = uuid4(), uuid4()
    holder = {"user": _user("copilot-a", tid_a)}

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
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(sf1)), base_url="http://v14.test") as client:
            rpt_id = (await client.post("/api/platform/traffic-intelligence/v06/analyze")).json()["data"]["report_id"]

            cp = (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/copilot")).json()["data"]
            assert cp["mode"] == "deterministic_offline_copilot"
            assert cp["narrative"]
            assert cp["why_conclusions"]
            assert cp["unresolved_questions"]
            assert all(h["is_fact"] is False for h in cp["separated_hypotheses"])
            assert all(s["operational"] is False for s in cp["recommended_investigative_steps"])
            assert cp["enforcement_enabled"] is False
            assert cp["enforcement_executed"] is False
            assert cp["is_simulated"] is True

            bad = await client.post(
                f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/copilot/decisions",
                json={"step_id": "rec-verify-evidence", "decision": "auto_execute"},
            )
            assert bad.status_code == 422

            ok = await client.post(
                f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/copilot/decisions",
                json={"step_id": "rec-verify-evidence", "decision": "challenged", "rationale": "Need second log source"},
            )
            assert ok.status_code == 201
            assert ok.json()["data"]["enforcement_executed"] is False
    await eng1.dispose()

    eng2 = create_async_engine(db_url, future=True)
    sf2 = async_sessionmaker(eng2, expire_on_commit=False, class_=AsyncSession)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(sf2)), base_url="http://v14.test") as client:
            cp2 = (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/copilot")).json()["data"]
            assert len(cp2["decisions"]) == 1
            assert cp2["decisions"][0]["decision"] == "challenged"

            holder["user"] = _user("copilot-b", tid_b)
            assert (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{rpt_id}/copilot")).status_code == 404
    finally:
        await eng2.dispose()
