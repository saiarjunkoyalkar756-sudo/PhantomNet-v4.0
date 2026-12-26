"""Stage 4 shadow-mode continuous log ingestion contract (offline/authorized only).

Safety invariants:
  - Fail-closed authorization guard: refuses to read ANY file/source unless an
    explicit written JSON authorization file lists that exact resolved path.
  - Strictly read-only, shadow-mode (`enforcement_enabled=False`,
    `enforcement_executed=False`, `is_simulated=True`).
  - Handles restarts cleanly (persisted byte-offset cursor + event deduplication),
    tracks malformed/dropped events, ingestion lag, sensor health, and operator
    shadow-mode verdicts (`true_positive`, `false_positive`, `benign_expected`,
    `needs_review`).
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend_api.traffic_intel.log_replay import parse_replay_records
from scripts.authlog_to_replay_jsonl import parse_auth_log_line

VALID_VERDICTS: frozenset[str] = frozenset(
    {"true_positive", "false_positive", "benign_expected", "needs_review"}
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_ts(raw: str | None) -> datetime | None:
    if not raw:
        return None
    text = str(raw).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class MonitoringAuthorizationError(PermissionError):
    """Raised whenever a source is not explicitly authorized in writing."""


def load_authorized_paths(auth_file: str | Path | None) -> frozenset[Path]:
    """Load resolved allowlisted log paths from an explicit written authorization JSON file.

    Enforces `authorized == true`, optional `expires_at` (UTC ISO-8601), and exact resolved path allowlist.
    """
    if not auth_file:
        return frozenset()
    p = Path(auth_file)
    if not p.is_file():
        return frozenset()
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("authorized") is not True:
        return frozenset()
    expires_raw = data.get("expires_at")
    if expires_raw is not None:
        expires_dt = _parse_ts(str(expires_raw))
        if expires_dt is None or expires_dt <= _utc_now():
            return frozenset()
    raw_paths = data.get("authorized_log_paths") or []
    if not isinstance(raw_paths, list):
        return frozenset()
    return frozenset(Path(item).resolve() for item in raw_paths if isinstance(item, str) and item.strip())


class ShadowModeIngestor:
    """Restart-safe, deduplicating, authorization-gated shadow-mode log ingestor."""

    def __init__(
        self,
        *,
        state_file: str | Path,
        authorization_file: str | Path | None = None,
        stale_after_seconds: int = 300,
    ) -> None:
        self._state_path = Path(state_file)
        self._auth_file = authorization_file
        self._stale_after_seconds = max(30, int(stale_after_seconds))
        self._state = self._load_state()

    def _load_state(self) -> dict[str, Any]:
        if not self._state_path.is_file():
            return {"cursors": {}, "seen_hashes": [], "verdicts": {}, "sensors": {}}
        return json.loads(self._state_path.read_text(encoding="utf-8"))

    def _save_state(self) -> None:
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._state, sort_keys=True, indent=2), encoding="utf-8")
        tmp.replace(self._state_path)

    def _require_authorized(self, source_path: Path) -> Path:
        resolved = source_path.resolve()
        allowed = load_authorized_paths(self._auth_file)
        if not allowed:
            raise MonitoringAuthorizationError(
                "MONITORING_AUTHORIZATION_REQUIRED: No valid written authorization file provided."
            )
        if resolved not in allowed:
            raise MonitoringAuthorizationError(
                f"MONITORING_AUTHORIZATION_DENIED: Path '{resolved}' is not in authorized_log_paths."
            )
        return resolved

    def ingest_file(
        self,
        source_path: str | Path,
        *,
        source_format: str = "auto",
        sensor_id: str | None = None,
        hmac_key: str = "",
        max_lines: int = 200,
    ) -> dict[str, Any]:
        """Read new lines from an authorized log file with cursor persistence and dedup."""
        resolved = self._require_authorized(Path(source_path))
        key = str(resolved)
        sid = sensor_id or resolved.name
        cursors: dict[str, int] = dict(self._state.get("cursors") or {})
        seen: set[str] = set(self._state.get("seen_hashes") or [])

        offset = int(cursors.get(key, 0))
        file_size = resolved.stat().st_size if resolved.is_file() else 0
        # Handle log rotation / truncation safely
        if file_size < offset:
            offset = 0

        raw_lines: list[str] = []
        new_offset = offset
        with resolved.open("r", encoding="utf-8", errors="replace") as fh:
            fh.seek(offset)
            for _ in range(max(1, min(max_lines, 200))):
                line = fh.readline()
                if not line:
                    break
                raw_lines.append(line)
                new_offset = fh.tell()

        dedup_count = 0
        dropped_count = 0
        records_to_parse: list[dict[str, Any]] = []
        now = _utc_now()
        max_lag_seconds = 0.0

        for line in raw_lines:
            stripped = line.strip()
            if not stripped:
                continue
            digest = hashlib.sha256(stripped.encode("utf-8")).hexdigest()[:24]
            if digest in seen:
                dedup_count += 1
                continue
            seen.add(digest)

            if source_format == "authlog":
                rec = parse_auth_log_line(stripped, hmac_key=hmac_key)
                if rec is None:
                    dropped_count += 1
                    continue
                records_to_parse.append(rec)
            else:
                try:
                    obj = json.loads(stripped)
                except json.JSONDecodeError:
                    dropped_count += 1
                    continue
                if not isinstance(obj, dict):
                    dropped_count += 1
                    continue
                records_to_parse.append(obj)

        replay_fmt = "firewall" if source_format == "authlog" else source_format
        accepted, rejected = parse_replay_records(records_to_parse, source_format=replay_fmt) if records_to_parse else ([], [])
        dropped_count += len(rejected)

        for ev in accepted:
            ev_dt = _parse_ts(ev.timestamp)
            if ev_dt is not None:
                lag = max(0.0, (now - ev_dt).total_seconds())
                if lag > max_lag_seconds:
                    max_lag_seconds = lag

        cursors[key] = new_offset
        self._state["cursors"] = cursors
        # Bound dedup ring to most recent 5000 hashes
        self._state["seen_hashes"] = sorted(seen)[-5000:]
        sensors = dict(self._state.get("sensors") or {})
        prev_sensor = dict(sensors.get(sid) or {})
        sensors[sid] = {
            "sensor_id": sid,
            "last_ingested_at": now.isoformat().replace("+00:00", "Z"),
            "last_offset": new_offset,
            "total_accepted": int(prev_sensor.get("total_accepted", 0)) + len(accepted),
            "total_deduplicated": int(prev_sensor.get("total_deduplicated", 0)) + dedup_count,
            "total_dropped": int(prev_sensor.get("total_dropped", 0)) + dropped_count,
            "max_lag_seconds": round(max_lag_seconds, 2),
            "health": "degraded" if dropped_count > 0 else "healthy",
        }
        self._state["sensors"] = sensors
        self._save_state()

        return {
            "sensor_id": sid,
            "accepted_count": len(accepted),
            "deduplicated_count": dedup_count,
            "dropped_count": dropped_count,
            "max_lag_seconds": round(max_lag_seconds, 2),
            "sensor_health": sensors[sid]["health"],
            "accepted_events": [e.model_dump(mode="json") for e in accepted],
            "enforcement_enabled": False,
            "enforcement_executed": False,
            "is_simulated": True,
        }

    def record_verdict(self, alert_id: str, verdict: str, *, operator: str, note: str = "") -> dict[str, Any]:
        """Track operator shadow-mode verdict for an alert."""
        v = verdict.strip().lower()
        if v not in VALID_VERDICTS:
            raise ValueError(f"Unsupported verdict '{verdict}'. Must be one of {sorted(VALID_VERDICTS)}.")
        entry = {
            "alert_id": alert_id,
            "verdict": v,
            "operator": operator,
            "note": note.strip()[:300],
            "recorded_at": _utc_now().isoformat().replace("+00:00", "Z"),
        }
        verdicts = dict(self._state.get("verdicts") or {})
        verdicts[alert_id] = entry
        self._state["verdicts"] = verdicts
        self._save_state()
        return entry

    def sensor_health(self, *, now: datetime | None = None) -> list[dict[str, Any]]:
        """Return health of all tracked sensors, marking silent sensors as `stale`."""
        ref = now or _utc_now()
        out: list[dict[str, Any]] = []
        for sid, info in sorted((self._state.get("sensors") or {}).items()):
            last_dt = _parse_ts(info.get("last_ingested_at"))
            age = (ref - last_dt).total_seconds() if last_dt else None
            health = str(info.get("health") or "unknown")
            if age is not None and age > self._stale_after_seconds:
                health = "stale"
            out.append({**info, "age_seconds": round(age, 1) if age is not None else None, "health": health})
        return out
