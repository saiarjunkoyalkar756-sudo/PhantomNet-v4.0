"""PhantomNet V2.4 Layer A-C source adapter, detector & API contract acceptance tests."""

from __future__ import annotations

from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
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
from backend_api.runtime.v06_decision_quality import run_v06_decision_quality
from backend_api.shared.database import Base, get_db
from backend_api.soar_engine.aws_security_group_adapter import AwsSecurityGroupContainmentAdapter
from backend_api.soar_engine.endpoint_containment_adapter import EndpointContainmentAdapter
from backend_api.soar_engine.wazuh_active_response_adapter import WazuhActiveResponseContainmentAdapter
from backend_api.traffic_intel.intrusion_detectors import (
    correlate_attack_chains,
    detect_port_scanning,
    detect_unusual_outbound_transfer,
    detect_web_exploitation,
)
from backend_api.traffic_intel.network_intelligence import (
    analyze_dns_metadata,
    analyze_protocol_metadata,
)
from backend_api.traffic_intel.ssh_detection import detect_ssh_incidents
from backend_api.traffic_intel.unified_pipeline import (
    MAX_UNIFIED_LINES,
    ingest_unified_offline_lines,
    parse_pfirewall_line,
    parse_web_access_line,
    parse_zeek_line,
)


def _forbid_live(*_args, **_kwargs):
    raise AssertionError("Live adapter must never be called during V2.4 tests.")


async def _forbid_live_async(*_args, **_kwargs):
    raise AssertionError("Live transport must never be called during V2.4 tests.")


def _install_live_spies(stack: ExitStack) -> list[MagicMock]:
    spies = [
        stack.enter_context(patch.object(EndpointContainmentAdapter, "execute", side_effect=_forbid_live)),
        stack.enter_context(patch.object(AwsSecurityGroupContainmentAdapter, "execute", side_effect=_forbid_live)),
        stack.enter_context(patch.object(WazuhActiveResponseContainmentAdapter, "execute", side_effect=_forbid_live)),
        stack.enter_context(patch.object(KafkaTelemetryReplicationTransport, "deliver", side_effect=_forbid_live_async)),
        stack.enter_context(patch.object(DisabledTelemetryReplicationTransport, "deliver", side_effect=_forbid_live_async)),
    ]
    return spies


def _assert_zero_live_calls(spies: list[MagicMock]) -> None:
    for spy in spies:
        assert spy.call_count == 0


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


def _make_app(sf, user_holder: dict):
    app = FastAPI()
    app.include_router(traffic_intel_routes.router)

    async def _db():
        async with sf() as db:
            yield db

    async def _usr():
        return user_holder["user"]

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = _usr
    return app


def test_web_access_logs_trigger_exploitation_detector_and_protocol_analytics() -> None:
    tid = uuid4()
    lines = [
        '203.0.113.41 - - [26/Dec/2026:12:00:01 +0000] "GET /admin/../../etc/passwd HTTP/1.1" 403',
        '203.0.113.41 - - [2026-12-26T12:00:02Z] "GET /search?q=1+UNION+SELECT+password+FROM+users HTTP/1.1" 500',
        '203.0.113.41 - - [26/Dec/2026:12:00:03 +0000] "POST /login?cmd=id HTTP/1.1" 403',
    ]
    ingested = ingest_unified_offline_lines({"web": lines}, tenant_id=tid)
    events = ingested["events"]
    assert len(events) == 3

    for ev in events:
        assert ev.provenance == "offline_replay:web"
        assert ev.timestamp.endswith("Z")
        datetime.fromisoformat(ev.timestamp.replace("Z", "+00:00"))
        assert "http_method" in ev.metadata and "method" in ev.metadata
        assert "request_path" in ev.metadata and "uri" in ev.metadata
        assert "http_status" in ev.metadata and "status" in ev.metadata

    findings = detect_web_exploitation(events)
    assert len(findings) == 1
    assert findings[0]["label"] == "web_exploitation_indicators"
    assert findings[0]["severity"] == "high"
    assert set(findings[0]["supporting_event_ids"]) == {ev.event_id for ev in events}
    assert findings[0]["enforcement_enabled"] is False
    assert findings[0]["enforcement_executed"] is False
    assert findings[0]["is_simulated"] is True

    proto = analyze_protocol_metadata(events)
    assert proto["http"]["method_distribution"] == {"GET": 2, "POST": 1}
    assert proto["http"]["status_distribution"] == {"403": 2, "500": 1}
    assert proto["sensitive_content_collected"] is False


@pytest.mark.asyncio
async def test_zeek_tsv_and_json_normalize_ts_metadata_and_trigger_detectors_and_v06() -> None:
    tid = uuid4()
    tsv_lines = [
        "#separator \\x09",
        "#fields\tts\tuid\tid.orig_h\tid.orig_p\tid.resp_h\tid.resp_p\tproto\tservice\tconn_state\torig_bytes\tresp_bytes\tquery\tqtype_name\trcode_name",
        "#types\ttime\tstring\taddr\tport\taddr\tport\tenum\tstring\tstring\tcount\tcount\tstring\tstring\tstring",
        # DNS query in TSV with unset '-' bytes & conn_state and float epoch ts
        "1735228810.123456\tCz1\t10.10.0.25\t51001\t198.51.100.53\t53\tudp\tdns\t-\t-\t-\texfil-chunk-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.example.invalid\tTXT\tNXDOMAIN",
        # Outbound high-volume exfiltration in TSV (RFC1918 -> public IP, orig_bytes >= 50MB)
        "1735228815.500\tCz2\t10.10.0.25\t51002\t198.51.100.200\t443\ttcp\tssl\tSF\t55000000\t1200\t-\t-\t-",
        # Port scan burst across 8 distinct ports in TSV + JSON
        "1735228820.100\tCz3\t10.10.0.25\t51003\t198.51.100.77\t21\ttcp\t-\tS0\t0\t0\t-\t-\t-",
        "1735228821.100\tCz4\t10.10.0.25\t51004\t198.51.100.77\t22\ttcp\tssh\tS0\t0\t0\t-\t-\t-",
        "1735228822.100\tCz5\t10.10.0.25\t51005\t198.51.100.77\t23\ttcp\t-\tS0\t0\t0\t-\t-\t-",
        "1735228823.100\tCz6\t10.10.0.25\t51006\t198.51.100.77\t25\ttcp\t-\tS0\t0\t0\t-\t-\t-",
        "#close\t2024-12-26-16-00-30",
    ]
    json_lines = [
        '{"ts": 1735228824.25, "id.orig_h": "10.10.0.25", "id.resp_h": "198.51.100.77", "id.resp_p": 80, "proto": "tcp", "conn_state": "REJ", "orig_bytes": 120, "resp_bytes": 0}',
        '{"ts": 1735228825.25, "id.orig_h": "10.10.0.25", "id.resp_h": "198.51.100.77", "id.resp_p": 443, "proto": "tcp", "conn_state": "SF", "orig_bytes": 240, "resp_bytes": 480}',
        '{"ts": 1735228826.25, "id.orig_h": "10.10.0.25", "id.resp_h": "198.51.100.77", "id.resp_p": 3389, "proto": "tcp", "conn_state": "S0", "orig_bytes": 64, "resp_bytes": 0}',
        '{"ts": 1735228827.25, "id.orig_h": "10.10.0.25", "id.resp_h": "198.51.100.77", "id.resp_p": 8080, "proto": "tcp", "conn_state": "RSTO", "orig_bytes": 64, "resp_bytes": 0}',
        '{"ts": 1735228828.25, "id.orig_h": "10.10.0.25", "id.resp_h": "198.51.100.53", "id.resp_p": 53, "proto": "udp", "service": "dns", "query": "exfil-chunk-bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb.example.invalid", "qtype_name": "A", "rcode_name": "NOERROR"}',
    ]

    ingested = ingest_unified_offline_lines({"zeek": tsv_lines + json_lines}, tenant_id=tid)
    events = ingested["events"]
    assert len(events) == 11
    assert ingested["skipped_reasons"].get("comment_or_header") == 4

    # Verify UTC ISO-8601 normalization and canonical metadata keys
    for ev in events:
        assert ev.timestamp.endswith("Z")
        assert "T" in ev.timestamp
        datetime.fromisoformat(ev.timestamp.replace("Z", "+00:00"))
        for v in ev.metadata.values():
            assert v != "-"

    dns_evs = [e for e in events if "query_name" in e.metadata]
    assert len(dns_evs) == 2
    for dev in dns_evs:
        assert dev.metadata["query_name"] == dev.metadata["query"]

    exfil_ev = [e for e in events if e.metadata.get("bytes_sent") == 55000000][0]
    assert exfil_ev.metadata["bytes_received"] == 1200
    assert exfil_ev.metadata["connection_state"] == "SF"
    assert exfil_ev.direction == "outbound"

    # Layer C detectors
    dns_meta = analyze_dns_metadata(events)
    assert dns_meta["dns_event_count"] == 2
    assert dns_meta["unique_domains"] == 2
    assert dns_meta["nxdomain_count"] == 1
    assert dns_meta["synthetic_tunnelling_indicator"] is True
    assert dns_meta["confirmed_tunnelling"] is False

    proto_meta = analyze_protocol_metadata(events)
    assert proto_meta["transport"]["connection_state_distribution"]["SF"] >= 1
    assert proto_meta["transport"]["connection_state_distribution"]["S0"] >= 1

    scans = detect_port_scanning(events)
    assert len(scans) == 1
    assert scans[0]["label"] == "port_scan_burst"
    assert scans[0]["distinct_port_count"] == 8

    exfils = detect_unusual_outbound_transfer(events)
    assert len(exfils) == 1
    assert exfils[0]["label"] == "unusual_outbound_transfer"
    assert exfils[0]["bytes_sent_total"] >= 55000000

    chains_out = correlate_attack_chains(events)
    assert chains_out["scan_finding_count"] == 1
    assert chains_out["exfil_finding_count"] == 1
    assert chains_out["chain_count"] == 1
    assert set(chains_out["chains"][0]["stages"]) == {"reconnaissance", "exfiltration"}
    assert chains_out["enforcement_enabled"] is False
    assert chains_out["enforcement_executed"] is False
    assert chains_out["is_simulated"] is True

    # V0.5/V0.6 must report ZERO malformed_timestamps_present warnings on normalized Zeek timestamps
    eng = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)
    try:
        with ExitStack() as stack:
            spies = _install_live_spies(stack)
            async with sf() as db:
                rpt = await run_v06_decision_quality(db, tenant_id=tid, events=events)
            _assert_zero_live_calls(spies)
        assert rpt["evidence_intelligence"]["malformed_timestamp_event_ids"] == []
        assert rpt["evidence_intelligence"]["missing_timestamp_event_ids"] == []
        assert "malformed_timestamps_present" not in rpt["evidence_intelligence"]["missing_evidence"]
        assert rpt["agent_count"] == 9
        assert rpt["enforcement_enabled"] is False
        assert rpt["enforcement_executed"] is False
        assert rpt["is_simulated"] is True
        assert rpt["can_self_approve"] is False
    finally:
        await eng.dispose()


def test_pfirewall_drop_maps_to_deny_and_unknown_info_does_not() -> None:
    tid = uuid4()
    drop_lines = [
        f"2026-12-26 17:00:0{i} DROP TCP 203.0.113.55 198.51.100.10 {42000 + i} 22"
        for i in range(6)
    ]
    drop_res = ingest_unified_offline_lines({"pfirewall": drop_lines}, tenant_id=tid)
    assert len(drop_res["events"]) == 6
    for ev in drop_res["events"]:
        assert ev.metadata["firewall_action"] == "DROP"
        assert ev.metadata["action"] == "DENY"
        assert ev.metadata["dest_port"] == 22

    ssh_from_drop = detect_ssh_incidents(drop_res["events"])
    assert ssh_from_drop["incident_count"] == 1
    assert ssh_from_drop["incidents"][0]["label"] == "ssh_auth_failures_only"
    assert ssh_from_drop["enforcement_enabled"] is False
    assert ssh_from_drop["enforcement_executed"] is False

    info_lines = [
        f"2026-12-26 17:05:0{i} INFO TCP 203.0.113.56 198.51.100.10 {43000 + i} 22"
        for i in range(6)
    ]
    info_res = ingest_unified_offline_lines({"pfirewall": info_lines}, tenant_id=tid)
    assert len(info_res["events"]) == 6
    for ev in info_res["events"]:
        assert ev.metadata["firewall_action"] == "INFO"
        assert ev.metadata.get("action") != "DENY"
        assert "action" not in ev.metadata

    ssh_from_info = detect_ssh_incidents(info_res["events"])
    assert ssh_from_info["incident_count"] == 0


def test_unified_pipeline_max_lines_and_skipped_reasons_diagnostics() -> None:
    tid = uuid4()
    assert MAX_UNIFIED_LINES == 500

    # Exactly 500 lines succeeds
    boundary_lines = [
        f"2026-12-26 18:00:00 DROP TCP 203.0.113.70 198.51.100.10 {10000 + i} 22"
        for i in range(MAX_UNIFIED_LINES)
    ]
    ok_res = ingest_unified_offline_lines({"pfirewall": boundary_lines}, tenant_id=tid)
    assert ok_res["total_events"] == MAX_UNIFIED_LINES

    # 501 lines raises ValueError
    with pytest.raises(ValueError, match="500"):
        ingest_unified_offline_lines(
            {"pfirewall": boundary_lines + ["2026-12-26 18:00:01 DROP TCP 203.0.113.70 198.51.100.10 20000 22"]},
            tenant_id=tid,
        )

    # Skipped reasons accuracy
    dup_web = '203.0.113.10 - - [2026-12-26T18:00:00Z] "GET /index.html HTTP/1.1" 200'
    diag = ingest_unified_offline_lines(
        {
            "web": [
                dup_web,
                dup_web,  # deduplicated (not counted as skipped)
                "",
                "   ",  # 2 empty lines
                "# comment line",  # 1 comment_or_header
                "unparseable-web-line",  # 1 malformed_or_unmatched
            ],
            "bogus_source": ["line1", "line2"],  # 2 unknown_source
        },
        tenant_id=tid,
    )
    assert diag["total_events"] == 1
    assert diag["deduplicated_count"] == 1
    assert diag["skipped_count"] == 6
    assert diag["skipped_reasons"] == {
        "empty_line": 2,
        "comment_or_header": 1,
        "malformed_or_unmatched": 1,
        "unknown_source": 2,
    }
    assert diag["enforcement_enabled"] is False
    assert diag["is_synthetic"] is True


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"lines_by_source": {}},
        {"lines_by_source": {"web": []}},
        {"lines_by_source": {"web": ['203.0.113.1 - - [2026-12-26T12:00:00Z] "GET /a HTTP/1.1" 200'], "ssh": "bad"}},
        {"lines_by_source": {"web": [123]}},
        {"lines_by_source": {"web": ['203.0.113.1 - - [2026-12-26T12:00:00Z] "GET /a HTTP/1.1" 200', None]}},
        {"lines_by_source": "not-a-dict"},
    ],
)
@pytest.mark.asyncio
async def test_replay_route_rejects_malformed_lines_by_source_with_422(tmp_path: Path, bad_payload: dict) -> None:
    db_file = tmp_path / "v24_bad_replay.sqlite"
    eng = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", future=True)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)
    holder = {"user": _user("v24-val", uuid4())}
    try:
        with ExitStack() as stack:
            spies = _install_live_spies(stack)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=_make_app(sf, holder)),
                base_url="http://v24.test",
            ) as client:
                resp = await client.post("/api/platform/traffic-intelligence/replay", json=bad_payload)
                assert resp.status_code == 422
            _assert_zero_live_calls(spies)
    finally:
        await eng.dispose()


@pytest.mark.asyncio
async def test_replay_route_e2e_exceeds_max_lines_and_layer_a_to_c_detectors(tmp_path: Path) -> None:
    db_file = tmp_path / "v24_e2e_replay.sqlite"
    eng = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", future=True)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)
    holder = {"user": _user("v24-e2e", uuid4())}

    too_many = [
        f"2026-12-26 19:00:00 DROP TCP 203.0.113.80 198.51.100.10 {10000 + i} 22"
        for i in range(MAX_UNIFIED_LINES + 1)
    ]

    from datetime import timezone as _tz
    zeek_ts_1 = datetime(2026, 12, 26, 19, 1, 1, tzinfo=_tz.utc).timestamp()
    zeek_ts_2 = datetime(2026, 12, 26, 19, 1, 2, tzinfo=_tz.utc).timestamp()

    try:
        with ExitStack() as stack:
            spies = _install_live_spies(stack)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=_make_app(sf, holder)),
                base_url="http://v24.test",
            ) as client:
                # 501 lines -> HTTP 422
                r_over = await client.post(
                    "/api/platform/traffic-intelligence/replay",
                    json={"lines_by_source": {"pfirewall": too_many}},
                )
                assert r_over.status_code == 422

                # Multi-source raw replay -> triggers web, port scan, exfil, SSH, DNS, protocol, and chain correlation
                r_ok = await client.post(
                    "/api/platform/traffic-intelligence/replay",
                    json={
                        "lines_by_source": {
                            "web": [
                                '10.20.0.5 - - [26/Dec/2026:19:01:00 +0000] "GET /admin/../../etc/passwd HTTP/1.1" 403',
                                "",
                            ],
                            "zeek": [
                                "#separator \\x09",
                                "#fields\tts\tid.orig_h\tid.resp_h\tid.resp_p\tproto\tservice\tconn_state\torig_bytes\tresp_bytes\tquery",
                                f"{zeek_ts_1}\t10.20.0.5\t198.51.100.53\t53\tudp\tdns\t-\t-\t-\tc2-beacon.example.invalid",
                                f"{zeek_ts_2}\t10.20.0.5\t198.51.100.99\t443\ttcp\tssl\tSF\t60000000\t100\t-",
                            ],
                            "pfirewall": [
                                f"2026-12-26 19:01:0{i} DROP TCP 10.20.0.5 198.51.100.10 {44000 + i} 22"
                                for i in range(5)
                            ],
                        }
                    },
                )
                assert r_ok.status_code == 201, r_ok.text
                rep = r_ok.json()["data"]
                assert rep["accepted_count"] == 8
                assert rep["skipped_reasons"] == {"empty_line": 1, "comment_or_header": 2}
                assert rep["enforcement_enabled"] is False
                assert rep["enforcement_executed"] is False
                assert rep["is_simulated"] is True
                assert rep["can_self_approve"] is False

                # Network analytics reads normalized DNS & HTTP metadata
                net = (await client.get("/api/platform/traffic-intelligence/network/analytics")).json()["data"]
                assert net["dns_analytics"]["dns_event_count"] == 1
                assert net["dns_analytics"]["unique_domains"] == 1
                assert net["protocol_analytics"]["http"]["method_distribution"] == {"GET": 1}
                assert net["protocol_analytics"]["http"]["status_distribution"] == {"403": 1}
                assert net["protocol_analytics"]["transport"]["connection_state_distribution"] == {"SF": 1}

                # Intrusion endpoint detects web exploitation, SSH failure burst, exfil, and correlated attack chain
                intr = (await client.post("/api/platform/traffic-intelligence/intrusion/analyze")).json()["data"]
                assert intr["web_finding_count"] == 1
                assert intr["ssh_incident_count"] == 1
                assert intr["exfil_finding_count"] == 1
                assert intr["chain_count"] == 1
                assert intr["enforcement_enabled"] is False
                assert intr["enforcement_executed"] is False
                assert intr["is_simulated"] is True

                # Full V0.6 decision quality over replayed events
                v06 = (await client.post("/api/platform/traffic-intelligence/v06/analyze")).json()["data"]
                assert v06["agent_count"] == 9
                assert v06["evidence_intelligence"]["malformed_timestamp_event_ids"] == []
                assert v06["enforcement_enabled"] is False
                assert v06["enforcement_executed"] is False
                assert v06["is_simulated"] is True
                assert v06["can_self_approve"] is False
            _assert_zero_live_calls(spies)
    finally:
        await eng.dispose()


@pytest.mark.asyncio
async def test_zeek_out_of_range_epoch_and_infinite_numeric_fields_do_not_crash(tmp_path: Path) -> None:
    """Regression probe: out-of-range float ts (1e20) and 'inf' numeric fields must not raise OverflowError."""
    tid = uuid4()

    # 0 and negative epoch timestamps must normalize cleanly
    ev_zero = parse_zeek_line('{"ts": 0, "id.orig_h": "10.0.0.1", "id.resp_h": "1.2.3.4", "id.resp_p": 80}', tenant_id=tid)
    assert ev_zero is not None and ev_zero.timestamp == "1970-01-01T00:00:00Z"

    # Out-of-range numeric ts (1e20) and string 'inf' in numeric fields must not raise OverflowError
    res_overflow_ts = ingest_unified_offline_lines(
        {"zeek": ['{"ts": 1e20, "id.orig_h": "10.0.0.1", "id.resp_h": "1.2.3.4", "id.resp_p": 80}']},
        tenant_id=tid,
    )
    assert res_overflow_ts["enforcement_enabled"] is False

    res_inf_bytes = ingest_unified_offline_lines(
        {"zeek": ['{"ts": "1735228810.0", "id.orig_h": "10.0.0.1", "id.resp_h": "1.2.3.4", "orig_bytes": "inf"}']},
        tenant_id=tid,
    )
    assert res_inf_bytes["enforcement_enabled"] is False

    db_file = tmp_path / "v24_zeek_edge_replay.sqlite"
    eng = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", future=True)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)
    holder = {"user": _user("v24-zeek-edge", uuid4())}
    try:
        with ExitStack() as stack:
            spies = _install_live_spies(stack)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=_make_app(sf, holder)),
                base_url="http://v24-zeek.test",
            ) as client:
                r1 = await client.post(
                    "/api/platform/traffic-intelligence/replay",
                    json={"lines_by_source": {"zeek": ['{"ts": 1e20, "id.orig_h": "10.0.0.1", "id.resp_h": "1.2.3.4"}']}},
                )
                assert r1.status_code in {201, 422}
                r2 = await client.post(
                    "/api/platform/traffic-intelligence/replay",
                    json={"lines_by_source": {"zeek": ['{"ts": "1735228810.0", "id.orig_h": "10.0.0.1", "id.resp_h": "1.2.3.4", "orig_bytes": "inf"}']}},
                )
                assert r2.status_code in {201, 422}
            _assert_zero_live_calls(spies)
    finally:
        await eng.dispose()
