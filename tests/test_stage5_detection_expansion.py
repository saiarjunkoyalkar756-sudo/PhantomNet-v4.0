"""Stage 5 tests: web exploitation, port scanning, unusual outbound transfer,
and multi-stage attack-chain correlation (both attack and benign cases).
"""

from __future__ import annotations

from uuid import uuid4

from backend_api.traffic_intel.intrusion_detectors import (
    IntrusionDetectorConfig,
    correlate_attack_chains,
    detect_port_scanning,
    detect_unusual_outbound_transfer,
    detect_web_exploitation,
)
from backend_api.traffic_intel.models import NormalizedTrafficEvent

TID = uuid4()


def _ev(
    eid: str,
    ts: str,
    src: str,
    dst: str,
    *,
    proto: str = "TCP",
    direction: str = "inbound",
    provenance: str = "synthetic_stage5",
    meta: dict | None = None,
) -> NormalizedTrafficEvent:
    return NormalizedTrafficEvent(
        event_id=eid,
        tenant_id=TID,
        timestamp=ts,
        source_id=src,
        destination_id=dst,
        protocol_label=proto,
        event_category="connection",
        direction=direction,
        metadata=dict(meta or {}),
        is_synthetic=True,
        provenance=provenance,
        scenario="stage5_dev",
    )


def test_web_exploitation_attack_and_benign() -> None:
    attack = [
        _ev("w1", "2026-12-25T10:00:01Z", "198.51.100.10", "web-1", proto="HTTPS", meta={"http_method": "GET", "http_status": 404, "request_path": "/../../etc/passwd"}),
        _ev("w2", "2026-12-25T10:00:05Z", "198.51.100.10", "web-1", proto="HTTPS", meta={"http_method": "GET", "http_status": 400, "request_path": "/search?q=UNION SELECT * FROM users"}),
    ]
    res = detect_web_exploitation(attack)
    assert len(res) == 1
    assert res[0]["label"] == "web_exploitation_indicators"
    assert res[0]["compromise_suspected"] is False
    assert set(res[0]["supporting_event_ids"]) == {"w1", "w2"}
    assert res[0]["enforcement_executed"] is False

    benign = [
        _ev("wb1", "2026-12-25T10:01:00Z", "192.0.2.5", "web-1", proto="HTTPS", meta={"http_method": "GET", "http_status": 200, "request_path": "/dashboard"}),
        _ev("wb2", "2026-12-25T10:01:05Z", "192.0.2.5", "web-1", proto="HTTPS", meta={"http_method": "GET", "http_status": 404, "request_path": "/favicon.ico"}),
    ]
    assert detect_web_exploitation(benign) == []


def test_port_scanning_attack_and_benign() -> None:
    attack = [
        _ev(f"p{i}", f"2026-12-25T10:05:0{i}Z", "203.0.113.40", "host-1", meta={"dest_port": 20 + i})
        for i in range(10)
    ]
    res = detect_port_scanning(attack)
    assert len(res) == 1
    assert res[0]["label"] == "port_scan_burst"
    assert res[0]["distinct_port_count"] == 10

    benign = [
        _ev("pb1", "2026-12-25T10:06:00Z", "192.0.2.10", "host-1", meta={"dest_port": 443}),
        _ev("pb2", "2026-12-25T10:06:05Z", "192.0.2.10", "host-1", meta={"dest_port": 80}),
    ]
    assert detect_port_scanning(benign) == []


def test_unusual_outbound_transfer_attack_and_benign() -> None:
    attack = [
        _ev("e1", "2026-12-25T10:10:00Z", "host-int-1", "198.51.100.200", direction="outbound", meta={"bytes_sent": 35_000_000}),
        _ev("e2", "2026-12-25T10:11:00Z", "host-int-1", "198.51.100.200", direction="outbound", meta={"bytes_sent": 25_000_000}),
    ]
    res = detect_unusual_outbound_transfer(attack)
    assert len(res) == 1
    assert res[0]["label"] == "unusual_outbound_transfer"
    assert res[0]["bytes_sent_total"] == 60_000_000

    benign = [
        _ev("eb1", "2026-12-25T10:12:00Z", "host-int-1", "198.51.100.200", direction="outbound", meta={"bytes_sent": 50_000}),
    ]
    assert detect_unusual_outbound_transfer(benign) == []


def test_attack_chain_correlation_and_uncorrelated_benign() -> None:
    actor = "198.51.100.77"
    chain_events = [
        _ev(f"cs{i}", f"2026-12-25T11:00:0{i}Z", actor, "srv-1", meta={"dest_port": 100 + i})
        for i in range(9)
    ] + [
        _ev(f"cf{i}", f"2026-12-25T11:01:0{i}Z", actor, "srv-1", meta={"outcome": "ssh_auth_failed", "dest_port": 22})
        for i in range(5)
    ] + [
        _ev("ca1", "2026-12-25T11:01:30Z", actor, "srv-1", meta={"outcome": "ssh_auth_accepted", "dest_port": 22}),
        _ev("ce1", "2026-12-25T11:03:00Z", actor, "203.0.113.99", direction="outbound", meta={"bytes_sent": 60_000_000}),
    ]
    res = correlate_attack_chains(chain_events, config=IntrusionDetectorConfig())
    assert res["scan_finding_count"] == 1
    assert res["ssh_incident_count"] == 1
    assert res["exfil_finding_count"] == 1
    assert res["chain_count"] == 1
    ch = res["chains"][0]
    assert ch["severity"] == "critical"
    assert set(ch["stages"]) == {"reconnaissance", "credential_access", "exfiltration"}
    assert ch["enforcement_enabled"] is False
    assert ch["enforcement_executed"] is False

    # Single-stage benign activity does NOT create an attack chain
    benign_only = [
        _ev("bn1", "2026-12-25T11:10:00Z", "192.0.2.8", "srv-1", meta={"dest_port": 443}),
    ]
    assert correlate_attack_chains(benign_only)["chain_count"] == 0
