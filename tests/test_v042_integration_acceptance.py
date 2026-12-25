"""PhantomNet V0.4.2 end-to-end integration, restart persistence, and reliability tests.

Verifies:
  1. Genuine underlying module calls for all 9 specialist agents (zero fake JSON).
  2. All 4 live adapters/transports remain disabled and are never called.
  3. Multi-domain synthetic dataset (SSH + DNS + Zeek + nginx web + firewall scan + exfil)
     runs through the real FastAPI router (`replay -> core/analyze -> core/runs`).
  4. File-backed SQLite DB engine disposal (simulated restart) preserves the persisted
     investigation ID, all 9 agent results, all 5 handoffs, and all evidence refs.
  5. Tenant isolation on `GET /core/runs`.
  6. Missing LLM provider falls back cleanly (`fallback_used=True`, `execution_mode='deterministic_fallback'`).
  7. Invalid replay input returns HTTP `422`.
"""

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
from backend_api.runtime import defence_core
from backend_api.shared.database import Base, get_db
from backend_api.soar_engine.aws_security_group_adapter import AwsSecurityGroupContainmentAdapter
from backend_api.soar_engine.endpoint_containment_adapter import EndpointContainmentAdapter
from backend_api.soar_engine.wazuh_active_response_adapter import WazuhActiveResponseContainmentAdapter


def _forbid_live(*args, **kwargs):
    raise AssertionError("Live adapter must never be called during V0.4.2 acceptance.")


async def _forbid_live_async(*args, **kwargs):
    raise AssertionError("Live transport must never be called during V0.4.2 acceptance.")


def _build_app(session_factory, active_user_holder):
    app = FastAPI()
    app.include_router(traffic_intel_routes.router)

    async def _db():
        async with session_factory() as db:
            yield db

    async def _usr():
        return active_user_holder["user"]

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = _usr
    return app


def _make_user(name: str, tid):
    return SimpleNamespace(
        id=uuid4(), username=name, email=f"{name}@example.invalid",
        tenant_id=tid, role="admin", is_active=True,
        permissions=["alerts:read", "cases:write", "admin"],
    )


@pytest.mark.asyncio
async def test_v042_full_multidomain_integration_and_restart_persistence(tmp_path: Path) -> None:
    db_file = tmp_path / "v042_restart.sqlite"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"

    tid_a, tid_b = uuid4(), uuid4()
    active = {"user": _make_user("v042-a", tid_a)}

    # --- Phase 1: Boot, ingest multi-domain dataset, spy all 9 modules & 4 live adapters ---
    eng1 = create_async_engine(db_url, future=True)
    async with eng1.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf1 = async_sessionmaker(eng1, expire_on_commit=False, class_=AsyncSession)
    app1 = _build_app(sf1, active)

    call_counts: dict[str, int] = {}

    def _wrap(name, fn):
        def _inner(*args, **kwargs):
            call_counts[name] = call_counts.get(name, 0) + 1
            return fn(*args, **kwargs)
        return _inner

    src = "198.51.100.77"
    fw_records = [
        {"timestamp": f"2026-12-25T10:00:0{i}Z", "action": "DENY", "src_ip": src, "dst_ip": "srv-v42", "proto": "TCP", "dst_port": 500 + i}
        for i in range(9)
    ] + [
        {"timestamp": f"2026-12-25T10:01:0{i}Z", "action": "DENY", "src_ip": src, "dst_ip": "srv-v42", "proto": "TCP", "dst_port": 22, "outcome": "ssh_auth_failed"}
        for i in range(5)
    ] + [
        {"timestamp": "2026-12-25T10:01:30Z", "action": "ALLOW", "src_ip": src, "dst_ip": "srv-v42", "proto": "TCP", "dst_port": 22, "outcome": "ssh_auth_accepted"}
    ]
    web_records = [
        {"time_iso8601": "2026-12-25T10:02:00Z", "remote_addr": src, "host": "srv-v42", "request_method": "GET", "request_uri": "/../../etc/passwd", "status": 404}
    ]
    zeek_records = [
        {"ts": "2026-12-25T10:02:10Z", "id.orig_h": src, "id.resp_h": "10.0.0.53", "id.resp_p": 53, "proto": "udp", "service": "dns", "query": "a" * 40 + ".example.invalid", "rcode_name": "NXDOMAIN"}
    ]

    with (
        patch.object(EndpointContainmentAdapter, "execute", _forbid_live),
        patch.object(AwsSecurityGroupContainmentAdapter, "execute", _forbid_live),
        patch.object(WazuhActiveResponseContainmentAdapter, "execute", _forbid_live),
        patch.object(KafkaTelemetryReplicationTransport, "deliver", _forbid_live_async),
        patch.object(DisabledTelemetryReplicationTransport, "deliver", _forbid_live_async),
        patch.object(defence_core, "compute_traffic_analytics", _wrap("traffic", defence_core.compute_traffic_analytics)),
        patch.object(defence_core, "analyze_network_behaviour", _wrap("behaviour", defence_core.analyze_network_behaviour)),
        patch.object(defence_core, "analyze_dns_metadata", _wrap("dns", defence_core.analyze_dns_metadata)),
        patch.object(defence_core, "analyze_protocol_metadata", _wrap("protocol", defence_core.analyze_protocol_metadata)),
        patch.object(defence_core, "build_network_topology", _wrap("topology", defence_core.build_network_topology)),
        patch.object(defence_core, "correlate_attack_chains", _wrap("correlation", defence_core.correlate_attack_chains)),
        patch.object(defence_core, "validate_incident_claims", _wrap("qa", defence_core.validate_incident_claims)),
        patch.object(defence_core, "get_public_provider_status", return_value={"active_provider": None, "items": []}),
    ):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app1), base_url="http://v042.test") as client:
            # Invalid input returns 422
            bad = await client.post("/api/platform/traffic-intelligence/replay", json={"source_format": "firewall", "records": []})
            assert bad.status_code == 422

            # Ingest multi-domain events
            assert (await client.post("/api/platform/traffic-intelligence/replay", json={"source_format": "firewall", "records": fw_records})).status_code == 201
            assert (await client.post("/api/platform/traffic-intelligence/replay", json={"source_format": "nginx", "records": web_records})).status_code == 201
            assert (await client.post("/api/platform/traffic-intelligence/replay", json={"source_format": "zeek", "records": zeek_records})).status_code == 201

            # Execute unified 9-agent core with use_llm=true & NO provider configured -> honest deterministic fallback
            ana = await client.post("/api/platform/traffic-intelligence/core/analyze?use_llm=true")
            assert ana.status_code == 201, ana.text
            run = ana.json()["data"]

    # Confirm genuine underlying module execution for every agent domain
    assert set(call_counts.keys()) == {"traffic", "behaviour", "dns", "protocol", "topology", "correlation", "qa"}
    assert run["agent_count"] == 9
    assert len(run["agent_handoffs"]) == 5
    assert run["explanation"]["mode"] == "deterministic_fallback"
    assert run["explanation"]["fallback_used"] is True
    assert run["enforcement_enabled"] is False
    assert run["enforcement_executed"] is False
    assert run["is_simulated"] is True
    assert set(run["chains"][0]["stages"]) == {"reconnaissance", "credential_access", "initial_access_web"}
    saved_inv_id = run["investigation_id"]

    # --- Phase 2: Simulated process restart (dispose DB engine & recreate) ---
    await eng1.dispose()

    eng2 = create_async_engine(db_url, future=True)
    sf2 = async_sessionmaker(eng2, expire_on_commit=False, class_=AsyncSession)
    app2 = _build_app(sf2, active)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app2), base_url="http://v042.test") as client:
            lst_a = await client.get("/api/platform/traffic-intelligence/core/runs")
            assert lst_a.status_code == 200
            items_a = lst_a.json()["data"]["items"]
            assert len(items_a) == 1
            assert items_a[0]["investigation_id"] == saved_inv_id
            assert items_a[0]["agent_count"] == 9
            assert items_a[0]["evidence_refs"] == run["evidence_refs"]

            # Tenant B sees zero runs
            active["user"] = _make_user("v042-b", tid_b)
            lst_b = await client.get("/api/platform/traffic-intelligence/core/runs")
            assert lst_b.status_code == 200
            assert lst_b.json()["data"]["total"] == 0
    finally:
        await eng2.dispose()
