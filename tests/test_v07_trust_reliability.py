"""PhantomNet V0.7 trust, reliability, determinism, and explainability tests."""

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
from backend_api.runtime.v06_decision_quality import (
    build_evidence_intelligence,
    run_independent_challenge,
    run_v06_decision_quality,
)
from backend_api.shared.database import Base, get_db
from backend_api.soar_engine.aws_security_group_adapter import AwsSecurityGroupContainmentAdapter
from backend_api.soar_engine.endpoint_containment_adapter import EndpointContainmentAdapter
from backend_api.soar_engine.wazuh_active_response_adapter import WazuhActiveResponseContainmentAdapter
from backend_api.traffic_intel.models import NormalizedTrafficEvent


def _forbid_live(*args, **kwargs):
    raise AssertionError("Live adapter must never be called during V0.7 tests.")


async def _forbid_live_async(*args, **kwargs):
    raise AssertionError("Live transport must never be called during V0.7 tests.")


def _ev(tid, eid, ts, src, dst, *, prov="offline_replay:firewall", meta=None):
    return NormalizedTrafficEvent(
        event_id=eid,
        tenant_id=tid,
        timestamp=ts,
        source_id=src,
        destination_id=dst,
        protocol_label="TCP",
        event_category="connection",
        direction="inbound",
        metadata=dict(meta or {}),
        is_synthetic=True,
        provenance=prov,
        scenario="v07_test",
    )


def _user(name: str, tid):
    return SimpleNamespace(
        id=uuid4(), username=name, email=f"{name}@example.invalid",
        tenant_id=tid, role="admin", is_active=True,
        permissions=["alerts:read", "cases:write", "admin"],
    )


def test_v07_direct_agent_and_report_ref_audit_catches_fabricated_ids() -> None:
    tid = uuid4()
    ev = _ev(tid, "real-1", "2026-12-26T09:00:00Z", "203.0.113.5", "h1")
    fake_v05 = {
        "evidence_refs": ["real-1", "bad-report-ref"],
        "agent_results": [{"agent_id": "network_traffic", "evidence_references": ["bad-agent-ref"]}],
        "qa": {"verdict": "pass", "rejected_claims": []},
        "risk_explanation": {"risk_tier": "low", "confidence": 0.8},
    }
    ch = run_independent_challenge(events_by_id={"real-1": ev}, v05_report=fake_v05, disagreements=[])
    assert ch["challenge_status"] == "rejected"
    assert ch["agent_ref_audit"]["valid"] is False
    assert ch["agent_ref_audit"]["unknown_report_refs"] == ["bad-report-ref"]
    assert ch["agent_ref_audit"]["unknown_agent_refs"] == {"network_traffic": ["bad-agent-ref"]}


def test_v07_malformed_and_missing_timestamp_traceability() -> None:
    tid = uuid4()
    evs = [
        _ev(tid, "m-1", "", "203.0.113.10", "h1"),
        _ev(tid, "m-2", "not-a-date", "203.0.113.10", "h1", prov="offline_replay:zeek"),
        _ev(tid, "m-2", "not-a-date", "203.0.113.10", "h1", prov="offline_replay:zeek"),
    ]
    intel = build_evidence_intelligence(
        evs,
        {"edges": [{"relation_kind": "observed"}]},
        {"rejected_claims": []},
        timestamp_warnings=["m-1", "m-2"],
    )
    assert intel["missing_timestamp_event_ids"] == ["m-1"]
    assert intel["malformed_timestamp_event_ids"] == ["m-2"]
    assert intel["duplicate_event_id_list"] == ["m-2"]
    assert "malformed_timestamps_present" in intel["missing_evidence"]
    assert "missing_timestamps_present" in intel["missing_evidence"]
    assert intel["quality"] == "low"


@pytest.mark.asyncio
async def test_v07_determinism_explainability_and_safety_spies() -> None:
    tid = uuid4()
    evs = [
        _ev(tid, f"det-{i}", f"2026-12-26T09:00:0{i}Z", "203.0.113.42", "h-det", meta={"outcome": "ssh_auth_failed", "dest_port": 22})
        for i in range(6)
    ] + [
        _ev(tid, "det-z", "2026-12-26T09:00:10Z", "203.0.113.42", "h-det", prov="offline_replay:zeek", meta={"service": "ssh", "dest_port": 22}),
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
                r1 = await run_v06_decision_quality(db, tenant_id=tid, events=evs)
                r2 = await run_v06_decision_quality(db, tenant_id=tid, events=evs)

        assert r1["report_id"] != r2["report_id"]
        assert r1["content_fingerprint"] == r2["content_fingerprint"]
        assert r1["risk_intelligence"]["risk_confidence_explanation"]
        assert r1["cannot_conclude"]
        assert r1["evaluation_limitations"]
        assert r1["enforcement_enabled"] is False
        assert r1["enforcement_executed"] is False
        assert r1["is_simulated"] is True
        assert r1["can_self_approve"] is False
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_v07_api_pagination_and_tenant_isolation(tmp_path: Path) -> None:
    db_file = tmp_path / "v07_pag.sqlite"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    tid_a, tid_b = uuid4(), uuid4()
    holder = {"user": _user("v07-a", tid_a)}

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
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(sf)), base_url="http://v07.test") as client:
            for _ in range(3):
                r = await client.post("/api/platform/traffic-intelligence/v06/analyze")
                assert r.status_code == 201
            p1 = (await client.get("/api/platform/traffic-intelligence/v06/reports?limit=2&offset=0")).json()["data"]
            p2 = (await client.get("/api/platform/traffic-intelligence/v06/reports?limit=2&offset=2")).json()["data"]
            assert len(p1["items"]) == 2 and p1["offset"] == 0 and p1["limit"] == 2
            assert len(p2["items"]) == 1 and p2["offset"] == 2
            assert (await client.get("/api/platform/traffic-intelligence/v06/reports?offset=-1")).status_code == 422

            holder["user"] = _user("v07-b", tid_b)
            assert (await client.get("/api/platform/traffic-intelligence/v06/reports")).json()["data"]["total"] == 0
    finally:
        await eng.dispose()
