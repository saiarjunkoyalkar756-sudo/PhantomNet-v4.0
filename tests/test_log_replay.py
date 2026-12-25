"""Tests for read-only offline traffic log replay parser."""
from __future__ import annotations

import pytest

from backend_api.traffic_intel.log_replay import MAX_REPLAY_RECORDS, parse_replay_records


def test_parse_suricata_zeek_nginx_firewall_and_scrub_secrets() -> None:
    records = [
        {
            "timestamp": "2026-12-25T05:00:00Z",
            "event_type": "dns",
            "src_ip": "10.0.0.5",
            "dest_ip": "10.0.0.53",
            "proto": "UDP",
            "app_proto": "dns",
            "dns": {"rrname": "example.invalid", "rrtype": "A", "rcode": "NOERROR"},
        },
        {
            "ts": 1798174800,
            "id.orig_h": "10.0.0.6",
            "id.resp_h": "10.0.0.80",
            "service": "http",
            "conn_state": "SF",
            "duration": 0.24,
            "orig_bytes": 512,
            "resp_bytes": 2048,
        },
        {
            "time_iso8601": "2026-12-25T05:01:00Z",
            "remote_addr": "10.0.0.9",
            "host": "api.internal",
            "request_method": "GET",
            "status": 401,
            "body_bytes_sent": 128,
            "authorization": "Bearer super-secret-jwt-should-be-dropped",
        },
        {
            "timestamp": "2026-12-25T05:02:00Z",
            "action": "DENY",
            "src_ip": "10.0.0.15",
            "dst_ip": "10.0.0.22",
            "proto": "TCP",
            "dst_port": 22,
        },
        # Invalid generic record missing src/dst
        {"note": "bad record"},
        # Non-object record
        "not-a-dict",
    ]

    accepted, rejected = parse_replay_records(records, source_format="auto")
    assert len(accepted) == 4
    assert len(rejected) == 2

    provs = [e.provenance for e in accepted]
    assert provs == [
        "offline_replay:suricata",
        "offline_replay:zeek",
        "offline_replay:nginx",
        "offline_replay:firewall",
    ]
    # Sensitive header dropped completely
    nginx_ev = accepted[2]
    assert "authorization" not in nginx_ev.metadata
    assert "super-secret" not in str(nginx_ev.metadata)
    assert nginx_ev.metadata["http_status"] == 401


def test_replay_batch_limit_enforced() -> None:
    oversized = [{"source_id": "a", "destination_id": "b"} for _ in range(MAX_REPLAY_RECORDS + 1)]
    with pytest.raises(ValueError, match="exceeds maximum"):
        parse_replay_records(oversized)
