"""Gap 1 tests for scripts/live_windows_firewall_watcher.py (read-only, synthetic logs)."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pytest

from backend_api.traffic_intel.shadow_ingestor import MonitoringAuthorizationError
from scripts.live_windows_firewall_watcher import LiveFirewallWatcher


def _write_auth(path: Path, allowed_log: Path) -> Path:
    auth = path / "auth.json"
    auth.write_text(
        json.dumps({"authorized": True, "authorized_log_paths": [str(allowed_log.resolve())]}),
        encoding="utf-8",
    )
    return auth


def test_refuses_unauthorized_log_path(tmp_path: Path) -> None:
    log_file = tmp_path / "pfirewall.log"
    log_file.write_text("", encoding="utf-8")
    with pytest.raises(MonitoringAuthorizationError):
        LiveFirewallWatcher(
            log_path=log_file,
            state_file=tmp_path / "state.json",
            auth_file=None,
        )


def test_refuses_non_loopback_api_url(tmp_path: Path) -> None:
    log_file = tmp_path / "pfirewall.log"
    log_file.write_text("", encoding="utf-8")
    auth = _write_auth(tmp_path, log_file)
    with pytest.raises(ValueError, match="non-loopback"):
        LiveFirewallWatcher(
            log_path=log_file,
            state_file=tmp_path / "state.json",
            auth_file=auth,
            api_url="http://13.201.229.229:8001",
        )


def test_detects_vps_port_scan_and_deduplicates_across_restart(tmp_path: Path) -> None:
    log_file = tmp_path / "pfirewall.log"
    state_file = tmp_path / "state.json"
    header = "#Version: 1.5\n#Fields: date time action protocol src-ip dst-ip src-port dst-port size tcpflags tcpsyn tcpack tcpwin icmptype icmpcode info path\n"
    scan_lines = [
        f"2026-12-26 13:15:{10 + i:02d} DROP TCP 100.64.0.10 100.64.0.2 51234 {port} 0 S 0 0 0 - - - RECEIVE"
        for i, port in enumerate([22, 23, 80, 443, 445, 3389, 8080, 8443, 9000])
    ]
    log_file.write_text(header + "\n".join(scan_lines) + "\n", encoding="utf-8")
    auth = _write_auth(tmp_path, log_file)

    watcher = LiveFirewallWatcher(
        log_path=log_file,
        state_file=state_file,
        auth_file=auth,
        tenant_id=uuid4(),
        api_url="http://127.0.0.1:8001",
    )
    res1 = watcher.poll_once()
    assert res1["enforcement_enabled"] is False
    assert res1["enforcement_executed"] is False
    assert res1["is_simulated"] is True
    assert res1["new_events_count"] == 9
    assert res1["scan_alert_count"] >= 1
    assert res1["alerts"][0]["supporting_event_ids"]

    # Restart simulation: second watcher reading same state file must produce 0 duplicates
    watcher2 = LiveFirewallWatcher(
        log_path=log_file,
        state_file=state_file,
        auth_file=auth,
        tenant_id=uuid4(),
    )
    res2 = watcher2.poll_once()
    assert res2["new_events_count"] == 0
    assert res2["scan_alert_count"] == 0
