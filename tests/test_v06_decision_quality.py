"""PhantomNet V0.6 decision-quality tests covering agreement, disagreement,
contradictory/missing/duplicate evidence, fabricated evidence refs, partial
agent failure, insufficient evidence, restart persistence, tenant isolation,
and spies on all 4 live adapters/transports.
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
from backend_api.runtime.v06_decision_quality import (
    build_evidence_intelligence,
    run_v06_decision_quality,
)
from backend_api.shared.database import Base, get_db
from backend_api.soar_engine.aws_security_group_adapter import AwsSecurityGroupContainmentAdapter
from backend_api.soar_engine.endpoint_containment_adapter import EndpointContainmentAdapter
from backend_api.soar_engine.wazuh_active_response_adapter import WazuhActiveResponseContainmentAdapter
from backend_api.traffic_intel.models import NormalizedTrafficEvent


def _forbid_live(*args, **kwargs):
    raise AssertionError("Live adapter must never be called during V0.6 tests.")


async def _forbid_live_async(*args, **kwargs):
    raise AssertionError("Live transport must never be called during V0.6 tests.")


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
        scenario="v06_eval",
    )


def _user(name: str, tid):
    return SimpleNamespace(
        id=uuid4(), username=name, email=f"{name}@example.invalid",
        tenant_id=tid, role="admin", is_active=True,
        permissions=["alerts:read", "cases:write", "admin"],
    )


def test_evidence_intelligence_detects_duplicates_and_missing_context() -> None:
    tid = uuid4()
    dup = [
        _ev(tid, "d1", "2026-12-25T10:00:00Z", "198.51.100.1", "h1"),
        _ev(tid, "d1", "2026-12-25T10:00:00Z", "198.51.100.1", "h1"),
    ]
    intel = build_evidence_intelligence(dup, {"edges": [{"relation_kind": "observed"}]}, {"rejected_claims": []})
    assert intel["duplicate_event_ids"] == 1
    assert intel["quality"] == "low"
    assert "single_source_provenance_only" in intel["missing_evidence"]

    empty = build_evidence_intelligence([], {"edges": []}, {"rejected_claims": []})
    assert empty["quality"] == "none"
    assert "no_source_events" in empty["missing_evidence"]


@pytest.mark.asyncio
async def test_v06_disagreement_fabricated_ref_and_partial_failure() -> None:
    tid = uuid4()
    evs = [
        _ev(tid, f"sf-{i}", f"2026-12-25T10:00:0{i}Z", "198.51.100.40", "h-v6", meta={"outcome": "ssh_auth_failed", "dest_port": 22})
        for i in range(6)
    ] + [
        _ev(tid, "sa-ok", "2026-12-25T10:00:30Z", "198.51.100.40", "h-v6", meta={"outcome": "ssh_auth_accepted", "dest_port": 22}),
        _ev(tid, "z-1", "2026-12-25T10:00:31Z", "198.51.100.40", "h-v6", prov="offline_replay:zeek", meta={"service": "ssh", "dest_port": 22}),
    ]
    fabricated = [
        {
            "claim_id": "clm-fab-1",
            "claim_type": "compromise_suspected",
            "statement": "Fabricated ref",
            "supporting_event_ids": ["nonexistent-id-999"],
        }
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
            patch("backend_api.runtime.defence_core.analyze_dns_metadata", side_effect=RuntimeError("dns_fail")),
        ):
            async with sessions() as db:
                rpt = await run_v06_decision_quality(db, tenant_id=tid, events=evs, extra_claims=fabricated)

        assert rpt["engine_version"] == "0.6.0"
        assert rpt["agent_count"] == 9
        assert rpt["consensus"]["outcome"] == "disputed"
        assert rpt["independent_challenge"]["challenge_status"] == "rejected"
        ctypes = {c["challenge_type"] for c in rpt["independent_challenge"]["challenges"]}
        assert "fabricated_evidence_ref" in ctypes
        assert "partial_agent_failure" in ctypes
        assert "qa_vs_risk" in ctypes
        assert rpt["risk_intelligence"]["severity"] == "critical"
        assert rpt["risk_intelligence"]["confidence"] < 0.6
        assert rpt["observed_facts"] and rpt["inferences"]
        assert rpt["enforcement_enabled"] is False
        assert rpt["enforcement_executed"] is False
        assert rpt["is_simulated"] is True
        assert rpt["can_self_approve"] is False
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_v06_api_insufficient_evidence_restart_and_tenant_isolation(tmp_path: Path) -> None:
    db_file = tmp_path / "v06_restart.sqlite"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    tid_a, tid_b = uuid4(), uuid4()
    holder = {"user": _user("v06-a", tid_a)}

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
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(sf1)), base_url="http://v06.test") as client:
        res = await client.post("/api/platform/traffic-intelligence/v06/analyze")
        assert res.status_code == 201, res.text
        rpt = res.json()["data"]
        assert rpt["consensus"]["outcome"] == "insufficient_evidence"
        assert rpt["consensus"]["weighted_confidence"] == 0.0
        saved_id = rpt["report_id"]
    await eng1.dispose()

    eng2 = create_async_engine(db_url, future=True)
    sf2 = async_sessionmaker(eng2, expire_on_commit=False, class_=AsyncSession)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(sf2)), base_url="http://v06.test") as client:
            assert (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{saved_id}")).status_code == 200
            holder["user"] = _user("v06-b", tid_b)
            assert (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{saved_id}")).status_code == 404
            assert (await client.get("/api/platform/traffic-intelligence/v06/reports")).json()["data"]["total"] == 0
    finally:
        await eng2.dispose()
