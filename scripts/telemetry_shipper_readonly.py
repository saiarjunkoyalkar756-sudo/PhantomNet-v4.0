#!/usr/bin/env python3
"""Read-only offline/tail telemetry shipper for PhantomNet (Layer 1).

Reads JSON/JSONL records from an existing local log file (Suricata EVE, Zeek,
nginx, or firewall JSON) and forwards scrubbed metadata batches to PhantomNet's
`/api/platform/traffic-intelligence/replay` endpoint.

Safety guarantees:
  - Strictly read-only: no packet capture, no raw sockets, no firewall changes.
  - Scrubs sensitive keys before network transmission.
  - Reads auth token strictly from env `PHANTOMNET_SHIPPER_TOKEN` (never CLI args).
  - Defaults to `dry_run=True` unless `--send` is explicitly passed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

_SENSITIVE_KEYS = frozenset(
    {
        "authorization",
        "cookie",
        "set-cookie",
        "password",
        "passwd",
        "secret",
        "token",
        "api_key",
        "apikey",
        "body",
        "payload",
        "raw_payload",
    }
)


def scrub_record(record: dict[str, Any]) -> dict[str, Any]:
    """Remove sensitive keys from a single log record before forwarding."""
    return {
        k: v
        for k, v in record.items()
        if str(k).strip().lower() not in _SENSITIVE_KEYS
    }


def read_jsonl_batch(log_path: Path, *, max_records: int = 50, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
    """Read up to `max_records` valid JSON object lines starting at byte `offset`."""
    batch: list[dict[str, Any]] = []
    if not log_path.exists():
        return batch, offset
    with log_path.open("r", encoding="utf-8", errors="replace") as fh:
        fh.seek(offset)
        while len(batch) < max_records:
            line = fh.readline()
            if not line:
                break
            offset = fh.tell()
            raw = line.strip()
            if not raw:
                continue
            try:
                parsed = json.loads(raw)
            except ValueError:
                continue
            if isinstance(parsed, dict):
                batch.append(scrub_record(parsed))
    return batch, offset


def ship_batch(
    endpoint_url: str,
    records: list[dict[str, Any]],
    *,
    source_format: str = "auto",
    timeout: float = 10.0,
) -> dict[str, Any]:
    """POST a scrubbed metadata batch to PhantomNet's replay endpoint."""
    token = os.getenv("PHANTOMNET_SHIPPER_TOKEN", "").strip()
    if not token:
        raise RuntimeError("PHANTOMNET_SHIPPER_TOKEN environment variable is required with --send.")
    payload = json.dumps({"source_format": source_format, "records": records}).encode("utf-8")
    req = urllib.request.Request(
        endpoint_url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310
        return json.loads(resp.read().decode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only JSONL telemetry shipper for PhantomNet")
    parser.add_argument("--file", required=True, help="Path to existing JSON/JSONL log file")
    parser.add_argument(
        "--url",
        default="http://127.0.0.1:8001/api/platform/traffic-intelligence/replay",
        help="PhantomNet replay endpoint URL",
    )
    parser.add_argument("--format", default="auto", choices=["auto", "nginx", "suricata", "zeek", "firewall", "generic"])
    parser.add_argument("--max-records", type=int, default=50)
    parser.add_argument("--send", action="store_true", help="Actually POST batch (otherwise dry-run)")
    args = parser.parse_args(argv)

    records, _ = read_jsonl_batch(Path(args.file), max_records=max(1, min(args.max_records, 200)))
    if not args.send:
        print(json.dumps({"dry_run": True, "record_count": len(records), "format": args.format}))
        return 0
    if not records:
        print(json.dumps({"sent": 0, "reason": "no_records"}))
        return 0
    try:
        res = ship_batch(args.url, records, source_format=args.format)
    except (RuntimeError, urllib.error.URLError, TimeoutError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
