"""Tests for the Network & Traffic AI Intelligence Engine (simulation-only)."""
from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.shared.database import Base
from backend_api.traffic_intel.fixtures import generate_synthetic_dataset
from backend_api.traffic_intel.models import SyntheticTrafficEventInput
from backend_api.traffic_intel.network_intelligence import (
    NETWORK_SPECIALIST_AGENTS,
    SYSTEM_GOVERNANCE_STATES,
    analyze_dns_metadata,
    analyze_network_behaviour,
    analyze_protocol_metadata,
    build_network_topology,
    compute_traffic_analytics,
    evaluate_data_quality,
    run_network_intelligence_analysis,
)
from backend_api.traffic_intel.pipeline import normalize_event


@pytest.mark.asyncio
async def test_network_analytics_dns_protocol_behaviour_topology_and_levels() -> None:
    tid = uuid4()
    raw = generate_synthetic_dataset("all")
    events = [normalize_event(e, tenant_id=tid) for e in raw]

    # Add synthetic DNS, HTTP/TLS, duplicate, unknown protocol & conflict fixtures
    events.extend([
        normalize_event(
            SyntheticTrafficEventInput(
                event_id="syn-dns-1",
                timestamp="2026-12-24T06:30:00Z",
                source_id="svc-web-01",
                destination_id="svc-dns-sim",
                protocol_label="DNS",
                event_category="protocol_observation",
                direction="outbound",
                metadata={"query_name": "a" * 50 + ".example.invalid", "query_type": "TXT", "rcode": "NXDOMAIN"},
            ),
            tenant_id=tid,
        ),
        normalize_event(
            SyntheticTrafficEventInput(
                event_id="syn-dns-2",
                timestamp="2026-12-24T06:30:05Z",
                source_id="svc-web-01",
                destination_id="svc-dns-sim",
                protocol_label="DNS",
                event_category="protocol_observation",
                direction="outbound",
                metadata={"query_name": "b" * 48 + ".example.invalid", "query_type": "TXT", "rcode": "NOERROR", "tls_version": "TLS1.3", "http_method": "GET", "http_status": 200},
            ),
            tenant_id=tid,
        ),
    ])

    dq = evaluate_data_quality(events)
    assert dq["missing_telemetry_treated_as_benign"] is False
    assert dq["total_events"] == len(events)

    analytics = compute_traffic_analytics(events)
    assert analytics["sample_size"] == len(events)
    assert analytics["flow_count"] > 0

    dns = analyze_dns_metadata(events)
    assert dns["dns_event_count"] == 2
    assert dns["nxdomain_count"] == 1
    assert dns["synthetic_tunnelling_indicator"] is True
    assert dns["confirmed_tunnelling"] is False

    proto = analyze_protocol_metadata(events)
    assert proto["encrypted_payload_visibility"] is False
    assert proto["http"]["method_distribution"]["GET"] == 1
    assert proto["tls"]["version_distribution"]["TLS1.3"] == 1

    findings = analyze_network_behaviour(events, tenant_id=tid)
    assert len(findings) >= 1
    assert all(f["is_malicious_confirmed"] is False for f in findings)

    topo = build_network_topology(events)
    assert topo["fabricated_relationships"] is False
    assert topo["edge_count"] > 0
    assert all(e["evidence_refs"] for e in topo["edges"])

    # Verify Level A / B / C orchestration + persistence + governance boundaries
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with session_factory() as db:
        r_a = await run_network_intelligence_analysis(db, tenant_id=tid, events=events, depth="A")
        r_b = await run_network_intelligence_analysis(db, tenant_id=tid, events=events, depth="B")
        r_c = await run_network_intelligence_analysis(db, tenant_id=tid, events=events, depth="C")
        await db.commit()

        assert r_a["selected_agents"] == []
        assert len(r_b["selected_agents"]) == 6
        assert len(r_c["selected_agents"]) == len(NETWORK_SPECIALIST_AGENTS) == 9
        assert r_c["qa_status"] == "pass"
        assert tuple(r_c["governance_states"]) == SYSTEM_GOVERNANCE_STATES
        assert r_c["live_telemetry_enabled"] is False
        assert r_c["enforcement_enabled"] is False
        assert r_c["enforcement_executed"] is False
        assert r_c["is_simulated"] is True

    await engine.dispose()


@pytest.mark.asyncio
async def test_data_quality_flags_issues_and_enforces_tenant_isolation() -> None:
    from sqlalchemy import select
    from backend_api.shared.database import GraphNodeRow
    from backend_api.traffic_intel.network_intelligence import NETWORK_RUN_SCOPE

    tid_a = uuid4()
    tid_b = uuid4()
    bad_events = [
        normalize_event(
            SyntheticTrafficEventInput(
                event_id="dup-1",
                timestamp="2026-12-24T07:00:10Z",
                source_id="a",
                destination_id="b",
                protocol_label="WEIRDPROTO",
                direction="inbound",
                metadata={},
            ),
            tenant_id=tid_a,
        ),
        normalize_event(
            SyntheticTrafficEventInput(
                event_id="dup-1",
                timestamp="2026-12-24T07:00:05Z",
                source_id="a",
                destination_id="b",
                protocol_label="HTTPS",
                direction="outbound",
                metadata={"note": "conflict"},
            ),
            tenant_id=tid_a,
        ),
    ]
    dq = evaluate_data_quality(bad_events)
    assert dq["quality_status"] == "degraded"
    assert dq["duplicate_count"] == 1
    assert dq["unknown_protocol_count"] == 1
    assert dq["missing_metadata_count"] == 1
    assert dq["out_of_order_count"] == 1
    assert dq["metadata_conflict_count"] == 1

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with session_factory() as db:
        await run_network_intelligence_analysis(db, tenant_id=tid_a, events=bad_events, depth="C")
        await db.commit()
        rows_a = (await db.execute(select(GraphNodeRow).where(GraphNodeRow.tenant_id == tid_a, GraphNodeRow.graph_scope == NETWORK_RUN_SCOPE))).scalars().all()
        rows_b = (await db.execute(select(GraphNodeRow).where(GraphNodeRow.tenant_id == tid_b, GraphNodeRow.graph_scope == NETWORK_RUN_SCOPE))).scalars().all()
        assert len(rows_a) == 1
        assert rows_b == []
        assert rows_a[0].attributes["qa_status"] == "escalate"
    await engine.dispose()
