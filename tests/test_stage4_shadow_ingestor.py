"""Stage 4 tests: fail-closed written authorization guard, restart-safe cursor,
deduplication, dropped/malformed accounting, lag, sensor health, and verdicts.

Uses disposable temp files only — never reads real system logs.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from backend_api.traffic_intel.shadow_ingestor import (
    MonitoringAuthorizationError,
    ShadowModeIngestor,
)


def _write_auth(tmp_path: Path, allowed: list[Path], *, authorized: bool = True) -> Path:
    auth_file = tmp_path / "monitoring_auth.json"
    auth_file.write_text(
        json.dumps({"authorized": authorized, "authorized_log_paths": [str(p) for p in allowed]}),
        encoding="utf-8",
    )
    return auth_file


def test_shadow_ingestor_fails_closed_without_written_authorization(tmp_path: Path) -> None:
    log_file = tmp_path / "synthetic_auth.log"
    log_file.write_text("2026-12-25T10:00:01Z host-a sshd[1]: Failed password for u from 198.51.100.1 port 1111 ssh2\n")
    state = tmp_path / "state.json"

    # No auth file
    with pytest.raises(MonitoringAuthorizationError, match="AUTHORIZATION_REQUIRED"):
        ShadowModeIngestor(state_file=state).ingest_file(log_file, source_format="authlog")

    # Auth file lists a different path
    other = tmp_path / "other.log"
    auth_file = _write_auth(tmp_path, [other])
    with pytest.raises(MonitoringAuthorizationError, match="AUTHORIZATION_DENIED"):
        ShadowModeIngestor(state_file=state, authorization_file=auth_file).ingest_file(log_file, source_format="authlog")

    # Auth file exists with authorized=False
    auth_false = _write_auth(tmp_path, [log_file], authorized=False)
    with pytest.raises(MonitoringAuthorizationError, match="AUTHORIZATION_REQUIRED"):
        ShadowModeIngestor(state_file=state, authorization_file=auth_false).ingest_file(log_file, source_format="authlog")


def test_shadow_ingestor_restart_dedup_drops_health_and_verdicts(tmp_path: Path) -> None:
    log_file = tmp_path / "events.jsonl"
    state = tmp_path / "state.json"
    auth_file = _write_auth(tmp_path, [log_file])

    ev1 = json.dumps({"timestamp": "2026-12-25T10:00:01Z", "event_type": "alert", "src_ip": "198.51.100.5", "dest_ip": "10.0.0.1", "proto": "TCP"})
    bad = "{not-json"
    log_file.write_text(f"{ev1}\n{bad}\n", encoding="utf-8")

    ing = ShadowModeIngestor(state_file=state, authorization_file=auth_file, stale_after_seconds=60)
    r1 = ing.ingest_file(log_file, source_format="suricata", sensor_id="suricata-sim")
    assert r1["accepted_count"] == 1
    assert r1["dropped_count"] == 1
    assert r1["sensor_health"] == "degraded"
    assert r1["enforcement_enabled"] is False
    assert r1["enforcement_executed"] is False

    # Simulate restart + append duplicate + new event
    ev2 = json.dumps({"timestamp": "2026-12-25T10:00:05Z", "event_type": "alert", "src_ip": "198.51.100.6", "dest_ip": "10.0.0.1", "proto": "TCP"})
    with log_file.open("a", encoding="utf-8") as fh:
        fh.write(f"{ev1}\n{ev2}\n")

    ing_restarted = ShadowModeIngestor(state_file=state, authorization_file=auth_file, stale_after_seconds=60)
    r2 = ing_restarted.ingest_file(log_file, source_format="suricata", sensor_id="suricata-sim")
    assert r2["accepted_count"] == 1
    assert r2["deduplicated_count"] == 1
    assert r2["dropped_count"] == 0
    assert r2["sensor_health"] == "healthy"

    # Sensor health marks silent sensor stale
    future = datetime.now(timezone.utc) + timedelta(seconds=120)
    health = ing_restarted.sensor_health(now=future)
    assert health[0]["health"] == "stale"

    # Shadow-mode operator verdict tracking
    v = ing_restarted.record_verdict("inc-sim-1", "true_positive", operator="owner", note="Verified in shadow mode.")
    assert v["verdict"] == "true_positive"
    with pytest.raises(ValueError, match="Unsupported verdict"):
        ing_restarted.record_verdict("inc-sim-2", "invalid_verdict", operator="owner")
