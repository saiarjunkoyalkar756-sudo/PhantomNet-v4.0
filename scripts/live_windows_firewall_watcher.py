# SPDX-License-Identifier: MIT
"""Gap 1 read-only live Windows Firewall log watcher (authorization-gated, localhost-only).

Reuses existing PhantomNet components:
- Authorization guard: `backend_api.traffic_intel.shadow_ingestor.load_authorized_paths`
- Parser: `backend_api.traffic_intel.unified_pipeline.parse_pfirewall_line`
- Detectors: `detect_port_scanning` (intrusion_detectors) & `detect_ssh_incidents` (ssh_detection)

Safety invariants:
- Refuses to read any log file unless explicitly listed in `--auth-file` with `"authorized": true`.
- Refuses non-loopback `--api-url` targets (only `127.0.0.1` / `localhost` allowed).
- Read-only; never modifies firewall rules, never calls live containment adapters.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from uuid import UUID, uuid4

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend_api.traffic_intel.intrusion_detectors import (  # noqa: E402
    IntrusionDetectorConfig,
    detect_port_scanning,
)
from backend_api.traffic_intel.models import NormalizedTrafficEvent  # noqa: E402
from backend_api.traffic_intel.shadow_ingestor import (  # noqa: E402
    MonitoringAuthorizationError,
    load_authorized_paths,
)
from backend_api.traffic_intel.ssh_detection import detect_ssh_incidents  # noqa: E402
from backend_api.traffic_intel.unified_pipeline import parse_pfirewall_line  # noqa: E402


def _assert_loopback_url(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError(f"Refusing non-loopback API URL '{url}'. PhantomNet must stay bound to localhost.")
    return url.rstrip("/")


def _assert_authorized_path(log_path: Path, auth_file: Path | None) -> Path:
    resolved = log_path.resolve()
    allowed = load_authorized_paths(auth_file)
    if not allowed:
        raise MonitoringAuthorizationError(
            "MONITORING_AUTHORIZATION_REQUIRED: Supply --auth-file with authorized=true and authorized_log_paths."
        )
    if resolved not in allowed:
        raise MonitoringAuthorizationError(
            f"MONITORING_AUTHORIZATION_DENIED: '{resolved}' is not listed in authorized_log_paths."
        )
    return resolved


class LiveFirewallWatcher:
    """Restart-safe, deduplicating, read-only Windows Firewall stream watcher."""

    def __init__(
        self,
        *,
        log_path: Path,
        state_file: Path,
        auth_file: Path | None,
        tenant_id: UUID | None = None,
        api_url: str | None = None,
        scan_min_distinct_ports: int = 8,
        scan_window_seconds: int = 120,
    ) -> None:
        self.log_path = _assert_authorized_path(log_path, auth_file)
        self.state_file = state_file
        self.tenant_id = tenant_id or uuid4()
        self.api_url = _assert_loopback_url(api_url)
        self._api_token = (os.getenv("PHANTOMNET_LOCAL_API_TOKEN") or "").strip()
        self.scan_min_distinct_ports = scan_min_distinct_ports
        self.scan_window_seconds = scan_window_seconds
        self._state = self._load_state()
        self._events_buffer: list[NormalizedTrafficEvent] = []

    def _post_replay_to_localhost(self, raw_pfirewall_lines: list[str]) -> dict[str, Any]:
        """Deliver newly parsed pfirewall lines to the localhost-only replay API.

        Never logs or returns bearer tokens; fails honestly (`delivered=False`) on error.
        """
        if not self.api_url or not raw_pfirewall_lines:
            return {"attempted": False, "delivered": False}
        endpoint = f"{self.api_url}/api/platform/traffic-intelligence/replay"
        headers = {"Content-Type": "application/json"}
        if self._api_token:
            headers["Authorization"] = f"Bearer {self._api_token}"
        body = json.dumps({"lines_by_source": {"pfirewall": raw_pfirewall_lines}}).encode("utf-8")
        req = urllib.request.Request(endpoint, data=body, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                return {
                    "attempted": True,
                    "delivered": 200 <= resp.status < 300,
                    "status_code": resp.status,
                }
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return {
                "attempted": True,
                "delivered": False,
                "error_type": type(exc).__name__,
            }

    def _load_state(self) -> dict[str, Any]:
        if not self.state_file.is_file():
            return {"offset": 0, "seen_hashes": [], "alerts_emitted": 0}
        return json.loads(self.state_file.read_text(encoding="utf-8"))

    def _save_state(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._state, sort_keys=True, indent=2), encoding="utf-8")
        tmp.replace(self.state_file)

    def poll_once(self, *, max_lines: int = 500) -> dict[str, Any]:
        offset = int(self._state.get("offset", 0))
        seen: set[str] = set(self._state.get("seen_hashes") or [])
        file_size = self.log_path.stat().st_size if self.log_path.is_file() else 0
        if file_size < offset:
            offset = 0  # log rotated / truncated

        new_lines: list[str] = []
        new_offset = offset
        if self.log_path.is_file():
            with self.log_path.open("r", encoding="utf-8", errors="replace") as fh:
                fh.seek(offset)
                for _ in range(max(1, max_lines)):
                    line = fh.readline()
                    if not line:
                        break
                    new_lines.append(line)
                    new_offset = fh.tell()

        parsed_events: list[NormalizedTrafficEvent] = []
        raw_accepted_lines: list[str] = []
        dedup_count = 0
        dropped_count = 0

        for line in new_lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            digest = hashlib.sha256(stripped.encode("utf-8")).hexdigest()[:24]
            if digest in seen:
                dedup_count += 1
                continue
            seen.add(digest)

            ev = parse_pfirewall_line(stripped, tenant_id=self.tenant_id)
            if ev is None:
                dropped_count += 1
                continue
            parsed_events.append(ev)
            raw_accepted_lines.append(stripped)

        self._events_buffer.extend(parsed_events)
        # Keep bounded rolling buffer
        self._events_buffer = self._events_buffer[-2000:]

        cfg = IntrusionDetectorConfig(
            scan_min_distinct_ports=self.scan_min_distinct_ports,
            scan_window_seconds=self.scan_window_seconds,
        )
        scan_findings = detect_port_scanning(self._events_buffer, config=cfg)
        ssh_result = detect_ssh_incidents(self._events_buffer)
        ssh_incidents = (
            list(ssh_result.get("incidents") or [])
            if isinstance(ssh_result, dict)
            else list(ssh_result or [])
        )

        alerts = list(scan_findings) + ssh_incidents
        api_delivery = self._post_replay_to_localhost(raw_accepted_lines) if alerts else {"attempted": False, "delivered": False}
        self._state["offset"] = new_offset
        self._state["seen_hashes"] = sorted(seen)[-5000:]
        self._state["alerts_emitted"] = int(self._state.get("alerts_emitted", 0)) + len(alerts)
        self._save_state()

        return {
            "log_path": str(self.log_path),
            "mode": "live_readonly",
            "new_events_count": len(parsed_events),
            "deduplicated_count": dedup_count,
            "dropped_count": dropped_count,
            "scan_alert_count": len(scan_findings),
            "auth_alert_count": len(ssh_incidents),
            "alerts": alerts,
            "api_delivery": api_delivery,
            "enforcement_enabled": False,
            "enforcement_executed": False,
            "is_simulated": False,
            "is_synthetic": False,
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only live Windows Firewall log watcher (Gap 1).")
    parser.add_argument("--log-path", required=True, help="Authorized pfirewall.log path.")
    parser.add_argument("--auth-file", required=True, help="Written JSON authorization file.")
    parser.add_argument("--state-file", default=".phantomnet/gap1_watcher_state.json")
    parser.add_argument("--api-url", default=None, help="Optional localhost-only API URL.")
    parser.add_argument("--poll-interval", type=float, default=2.0)
    parser.add_argument("--once", action="store_true", help="Poll once and exit.")
    args = parser.parse_args(argv)

    watcher = LiveFirewallWatcher(
        log_path=Path(args.log_path),
        state_file=Path(args.state_file),
        auth_file=Path(args.auth_file),
        api_url=args.api_url,
    )
    if args.once:
        print(json.dumps(watcher.poll_once(), indent=2, default=str))
        return 0

    try:
        while True:
            result = watcher.poll_once()
            if result["alerts"]:
                print(json.dumps(result, default=str), flush=True)
            time.sleep(max(0.5, args.poll_interval))
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
