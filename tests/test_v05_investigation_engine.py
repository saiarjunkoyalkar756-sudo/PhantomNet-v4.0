"""PhantomNet V0.5 end-to-end tests: attack-chain reconstruction, temporal
correlation, evidence intelligence graph, contradiction & false-positive analysis,
explainable risk, 9-agent integration, restart persistence, and tenant isolation.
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
from backend_api.shared.database import Base, get_db
from backend_api.soar_engine.aws_security_group_adapter import AwsSecurityGroupContainmentAdapter
from backend_api.soar_engine.endpoint_containment_adapter import EndpointContainmentAdapter
from backend_api.soar_engine.wazuh_active_response_adapter import WazuhActiveResponseContainmentAdapter


def _forbid_live(*args, **kwargs):
    raise AssertionError("Live adapter must never be called during V0.5 tests.")


async def _forbid_live_async(*args, **kwargs):
    raise AssertionError("Live transport must never be called during V0.5 tests.")


def _user(name: str, tid):
    return SimpleNamespace(
        id=uuid4(), username=name, email=f"{name}@example.invalid",
        tenant_id=tid, role="admin", is_active=True,
        permissions=["alerts:read", "cases:write", "admin"],
    )


def _build_app(sf, holder):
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


@pytest.mark.asyncio
async def test_v05_full_investigation_lifecycle_and_restart_persistence(tmp_path: Path) -> None:
    db_file = tmp_path / "v05_restart.sqlite"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    tid_a, tid_b = uuid4(), uuid4()
    holder = {"user": _user("v05-a", tid_a)}

    eng1 = create_async_engine(db_url, future=True)
    async with eng1.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf1 = async_sessionmaker(eng1, expire_on_commit=False, class_=AsyncSession)
    app1 = _build_app(sf1, holder)

    src = "198.51.100.66"
    fw = [
        {"timestamp": f"2026-12-25T10:00:0{i}Z", "action": "DENY", "src_ip": src, "dst_ip": "srv-v5", "proto": "TCP", "dst_port": 700 + i}
        for i in range(9)
    ] + [
        {"timestamp": f"2026-12-25T10:01:0{i}Z", "action": "DENY", "src_ip": src, "dst_ip": "srv-v5", "proto": "TCP", "dst_port": 22, "outcome": "ssh_auth_failed"}
        for i in range(5)
    ] + [
        {"timestamp": "2026-12-25T10:01:30Z", "action": "ALLOW", "src_ip": src, "dst_ip": "srv-v5", "proto": "TCP", "dst_port": 22, "outcome": "ssh_auth_accepted"}
    ]
    web = [
        {"time_iso8601": "2026-12-25T10:02:00Z", "remote_addr": src, "host": "srv-v5", "request_method": "GET", "request_uri": "/../../etc/passwd", "status": 404}
    ]
    zeek = [
        {"ts": "2026-12-25T10:02:10Z", "id.orig_h": src, "id.resp_h": "10.0.0.53", "id.resp_p": 53, "proto": "udp", "service": "dns", "query": "z" * 40 + ".example.invalid", "rcode_name": "NXDOMAIN"}
    ]

    with (
        patch.object(EndpointContainmentAdapter, "execute", _forbid_live),
        patch.object(AwsSecurityGroupContainmentAdapter, "execute", _forbid_live),
        patch.object(WazuhActiveResponseContainmentAdapter, "execute", _forbid_live),
        patch.object(KafkaTelemetryReplicationTransport, "deliver", _forbid_live_async),
        patch.object(DisabledTelemetryReplicationTransport, "deliver", _forbid_live_async),
    ):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app1), base_url="http://v05.test") as client:
            assert (await client.post("/api/platform/traffic-intelligence/replay", json={"source_format": "firewall", "records": fw})).status_code == 201
            assert (await client.post("/api/platform/traffic-intelligence/replay", json={"source_format": "nginx", "records": web})).status_code == 201
            assert (await client.post("/api/platform/traffic-intelligence/replay", json={"source_format": "zeek", "records": zeek})).status_code == 201

            res = await client.post("/api/platform/traffic-intelligence/v05/investigate")
            assert res.status_code == 201, res.text
            rpt = res.json()["data"]

    assert rpt["engine_version"] == "0.5.0"
    assert rpt["agent_count"] == 9
    assert len(rpt["agent_handoffs"]) == 5
    assert rpt["attack_chain_reconstruction"]["chain_count"] == 1
    assert rpt["attack_chain_reconstruction"]["total_span_seconds"] > 0
    assert rpt["evidence_graph"]["node_count"] > 10
    assert rpt["evidence_graph"]["edge_count"] > 10
    kinds = {e["relation_kind"] for e in rpt["evidence_graph"]["edges"]}
    assert kinds == {"observed", "inferred"}
    # Single suspicious web URI flagged as false-positive/indicator note
    fp_types = [n["type"] for n in rpt["contradiction_analysis"]["false_positive_notes"]]
    assert "single_event_web_probe" in fp_types
    assert rpt["risk_explanation"]["risk_tier"] == "critical"
    assert rpt["risk_explanation"]["risk_factors"]
    assert rpt["enforcement_enabled"] is False
    assert rpt["enforcement_executed"] is False
    assert rpt["is_simulated"] is True
    assert rpt["can_self_approve"] is False
    saved_id = rpt["report_id"]

    # Simulated restart
    await eng1.dispose()
    eng2 = create_async_engine(db_url, future=True)
    sf2 = async_sessionmaker(eng2, expire_on_commit=False, class_=AsyncSession)
    app2 = _build_app(sf2, holder)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app2), base_url="http://v05.test") as client:
            fetched = await client.get(f"/api/platform/traffic-intelligence/v05/reports/{saved_id}")
            assert fetched.status_code == 200
            assert fetched.json()["data"]["report_id"] == saved_id
            assert fetched.json()["data"]["investigation_id"] == rpt["investigation_id"]

            # Tenant isolation
            holder["user"] = _user("v05-b", tid_b)
            assert (await client.get(f"/api/platform/traffic-intelligence/v05/reports/{saved_id}")).status_code == 404
            assert (await client.get("/api/platform/traffic-intelligence/v05/reports")).json()["data"]["total"] == 0
    finally:
        await eng2.dispose()


def test_v05_reconstruction_handles_missing_and_invalid_timestamps() -> None:
    from backend_api.runtime.v05_investigation_engine import build_attack_chain_reconstruction
    from backend_api.traffic_intel.models import NormalizedTrafficEvent

    tid = uuid4()
    evs = [
        NormalizedTrafficEvent(
            event_id="ts-bad",
            tenant_id=tid,
            timestamp="not-a-timestamp",
            source_id="198.51.100.1",
            destination_id="h1",
            protocol_label="TCP",
            event_category="connection",
            direction="inbound",
            metadata={},
            is_synthetic=True,
            provenance="test",
            scenario="ts_edge",
        ),
        NormalizedTrafficEvent(
            event_id="ts-ok",
            tenant_id=tid,
            timestamp="2026-12-25T10:00:00Z",
            source_id="198.51.100.1",
            destination_id="h1",
            protocol_label="TCP",
            event_category="connection",
            direction="inbound",
            metadata={},
            is_synthetic=True,
            provenance="test",
            scenario="ts_edge",
        ),
    ]
    rec = build_attack_chain_reconstruction(evs, [], [])
    assert [t["event_id"] for t in rec["timeline"]] == ["ts-ok", "ts-bad"]
    assert rec["timestamp_warnings"] == ["ts-bad"]
    assert rec["timeline"][1]["delta_seconds"] is None
    assert rec["timeline"][1]["timestamp_valid"] is False

