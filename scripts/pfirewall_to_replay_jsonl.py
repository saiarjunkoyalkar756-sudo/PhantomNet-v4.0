#!/usr/bin/env python3
"""Read-only Windows Defender Firewall `pfirewall.log` -> PhantomNet replay JSONL converter.

Safety guarantees:
  - Strictly read-only; never modifies Windows Firewall rules or captures live packets.
  - Emits sanitized firewall metadata compatible with
    `POST /api/platform/traffic-intelligence/replay` (`source_format="firewall"`)
    and `detect_port_scanning()`.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def parse_pfirewall_line(line: str) -> dict[str, Any] | None:
    """Parse one standard Windows Defender Firewall log line into a replay dict."""
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None
    parts = stripped.split()
    if len(parts) < 8:
        return None

    date_s, time_s, raw_action, proto, src_ip, dst_ip, src_port_s, dst_port_s = parts[:8]
    if src_ip == "-" or dst_ip == "-":
        return None

    action_up = raw_action.upper()
    action = "ALLOW" if action_up == "ALLOW" else "DENY"

    def _port(val: str) -> int | None:
        try:
            p = int(val)
            return p if 1 <= p <= 65535 else None
        except ValueError:
            return None

    return {
        "timestamp": f"{date_s}T{time_s}Z",
        "action": action,
        "src_ip": src_ip,
        "dst_ip": dst_ip,
        "proto": proto.upper(),
        "src_port": _port(src_port_s),
        "dst_port": _port(dst_port_s),
        "outcome": f"pfirewall_{action_up.lower()}",
    }


def convert_pfirewall_log(path: Path, *, max_records: int = 200) -> list[dict[str, Any]]:
    """Read up to `max_records` sanitized entries from a `pfirewall.log` file."""
    if not path.is_file():
        return []
    out: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            rec = parse_pfirewall_line(line)
            if rec is not None:
                out.append(rec)
    return out[-max(1, min(max_records, 200)):]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert Windows pfirewall.log lines into PhantomNet replay JSONL")
    parser.add_argument(
        "--input",
        default=r"C:\Windows\System32\LogFiles\Firewall\pfirewall.log",
        help="Path to exported pfirewall.log",
    )
    parser.add_argument("--output", default="", help="Optional output JSONL path (defaults to stdout)")
    parser.add_argument("--max-records", type=int, default=200)
    args = parser.parse_args(argv)

    records = convert_pfirewall_log(Path(args.input), max_records=args.max_records)
    lines = [json.dumps(r) for r in records]
    if args.output:
        Path(args.output).write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        print(json.dumps({"converted": len(records), "output": args.output}))
    else:
        for ln in lines:
            print(ln)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
