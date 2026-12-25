"""PhantomNet V2.3 core product integration tests (`POST /replay` unified pipeline -> 9-agent analysis -> orchestration -> memory)."""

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
    raise AssertionError("Live adapter must never be called during V2.3 tests.")


async def _forbid_live_async(*args, **kwargs):
    raise AssertionError("Live transport must never be called during V2.3 tests.")


def _user(name: str, tid, perms=None):
    return SimpleNamespace(
        id=uuid4(), username=name, email=f"{name}@example.invalid",
        tenant_id=tid, role="admin", is_active=True,
        permissions=perms if perms is not None else ["alerts:read", "cases:write", "admin"],
    )


@pytest.mark.asyncio
async def test_v23_replay_unified_lines_to_investigation_orchestration_and_memory(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PHANTOMNET_ACCOUNT_TOKEN_HMAC_KEY", "v23-test-hmac-key")
    db_file = tmp_path / "v23_int.sqlite"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    tid_a, tid_b = uuid4(), uuid4()
    holder = {"user": _user("v23-a", tid_a)}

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

    eng = create_async_engine(db_url, future=True)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)

    ssh_dup = "2026-12-26T17:00:01Z h-ssh sshd[1]: Failed password for invalid user mallory from 203.0.113.90 port 41001 ssh2"
    try:
        with (
            patch.object(EndpointContainmentAdapter, "execute", _forbid_live),
            patch.object(AwsSecurityGroupContainmentAdapter, "execute", _forbid_live),
            patch.object(WazuhActiveResponseContainmentAdapter, "execute", _forbid_live),
            patch.object(KafkaTelemetryReplicationTransport, "deliver", _forbid_live_async),
            patch.object(DisabledTelemetryReplicationTransport, "deliver", _forbid_live_async),
        ):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(sf)), base_url="http://v23.test") as client:
                # Empty lines_by_source rejected with 422
                assert (await client.post("/api/platform/traffic-intelligence/replay", json={"lines_by_source": {}})).status_code == 422

                # Multi-source unified raw replay with duplicate + malformed line
                r_rep = await client.post(
                    "/api/platform/traffic-intelligence/replay",
                    json={
                        "lines_by_source": {
                            "ssh": [
                                ssh_dup,
                                ssh_dup,
                                "2026-12-26T17:00:02Z h-ssh sshd[2]: Accepted password for invalid user mallory from 203.0.113.90 port 41002 ssh2",
                                "malformed ssh line",
                            ],
                            "pfirewall": [
                                "#Fields: date time action protocol src-ip dst-ip src-port dst-port",
                                "2026-12-26 17:00:03 DROP TCP 203.0.113.90 198.51.100.10 42000 22",
                            ],
                            "zeek": [
                                '{"ts":"2026-12-26T17:00:04Z","id.orig_h":"203.0.113.90","id.resp_h":"198.51.100.53","id.resp_p":53,"proto":"udp","query":"example.invalid"}',
                                "not-json-zeek",
                            ],
                            "web": [
                                '203.0.113.90 - - [2026-12-26T17:00:05Z] "GET /admin/../etc/passwd HTTP/1.1" 404',
                            ],
                        }
                    },
                )
                assert r_rep.status_code == 201, r_rep.text
                rep = r_rep.json()["data"]
                assert rep["mode"] == "offline_unified_raw_replay"
                assert rep["deduplicated_count"] == 1
                assert rep["skipped_count"] == 3  # malformed ssh, pfirewall header, not-json-zeek
                assert rep["password_spraying_pseudonymization"] == "hmac_sha256"
                assert rep["enforcement_enabled"] is False
                assert rep["enforcement_executed"] is False
                assert rep["is_simulated"] is True

                # Run full 9-agent + decision-quality analysis over persisted replayed events
                r1 = (await client.post("/api/platform/traffic-intelligence/v06/analyze")).json()["data"]
                assert r1["agent_count"] == 9
                assert r1["evidence_intelligence"]["total_events"] >= 4
                assert r1["enforcement_executed"] is False

                # Second report checks historical memory separation
                r2 = (await client.post("/api/platform/traffic-intelligence/v06/analyze")).json()["data"]
                mem = (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{r2['report_id']}/memory")).json()["data"]
                assert mem["historical_only"] is True
                assert mem["is_current_fact"] is False
                assert mem["total"] >= 1

                # Orchestration returns both investigations
                orch = (await client.get("/api/platform/traffic-intelligence/v06/orchestration")).json()["data"]
                assert orch["total_investigations"] == 2

                # Cross-tenant isolation
                holder["user"] = _user("v23-b", tid_b)
                assert (await client.get("/api/platform/traffic-intelligence/v06/orchestration")).json()["data"]["total_investigations"] == 0
                assert (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{r1['report_id']}/memory")).status_code == 404
    finally:
        await eng.dispose()
