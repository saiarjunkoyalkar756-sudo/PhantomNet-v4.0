"""Tests for read-only Windows Defender Firewall (`pfirewall.log`) -> replay JSONL
integrated end-to-end with `detect_port_scanning()`.

Uses disposable synthetic temp files only (never reads live Windows Firewall logs).
"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from backend_api.traffic_intel.intrusion_detectors import detect_port_scanning
from backend_api.traffic_intel.log_replay import parse_replay_records
from backend_api.traffic_intel.pipeline import normalize_event
from scripts.pfirewall_to_replay_jsonl import convert_pfirewall_log


def test_pfirewall_scan_detected_and_benign_ignored(tmp_path: Path) -> None:
    fw_file = tmp_path / "pfirewall.log"
    lines = [
        "#Version: 1.5",
        "#Fields: date time action protocol src-ip dst-ip src-port dst-port size tcpflags tcpsyn tcpack tcpwin icmptype icmpcode info path",
    ]
    # Simulated VPS port scan touching 10 distinct ports
    for idx, port in enumerate([21, 22, 23, 25, 80, 110, 135, 139, 443, 445]):
        lines.append(
            f"2026-12-25 12:00:{idx:02d} DROP TCP 198.51.100.44 192.0.2.10 {51000+idx} {port} 0 S 0 0 0 - - - RECEIVE"
        )
    # Normal single-port HTTPS allow
    lines.append(
        "2026-12-25 12:01:00 ALLOW TCP 203.0.113.5 192.0.2.10 52001 443 0 S 0 0 0 - - - RECEIVE"
    )
    fw_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    records = convert_pfirewall_log(fw_file)
    assert len(records) == 11

    accepted, rejected = parse_replay_records(records, source_format="firewall")
    assert rejected == []
    tid = uuid4()
    normalized = [normalize_event(ev, tenant_id=tid) for ev in accepted]

    findings = detect_port_scanning(normalized)
    assert len(findings) == 1
    assert findings[0]["label"] == "port_scan_burst"
    assert findings[0]["source_id"] == "198.51.100.44"
    assert findings[0]["destination_id"] == "192.0.2.10"
    assert findings[0]["distinct_port_count"] == 10
    assert findings[0]["enforcement_enabled"] is False
    assert findings[0]["enforcement_executed"] is False
