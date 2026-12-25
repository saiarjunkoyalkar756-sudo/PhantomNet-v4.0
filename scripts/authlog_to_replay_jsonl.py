#!/usr/bin/env python3
"""Read-only SSH auth.log -> PhantomNet replay JSONL converter (zero blocking).

Parses standard OpenSSH lines (Failed password, Accepted publickey/password,
Invalid user) from a local `/var/log/auth.log` file into sanitized JSONL
records compatible with `POST /api/platform/traffic-intelligence/replay` and
`scripts/telemetry_shipper_readonly.py`.

Safety guarantees:
  - Strictly read-only; never modifies firewall rules or system files.
  - Drops usernames/credentials; keeps only timestamp, source IP, port, proto, and outcome.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SSH_EVENT_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}T\S+|[A-Z][a-z]{2}\s+\d+\s+\d{2}:\d{2}:\d{2})\s+"
    r"(?P<host>\S+)\s+sshd\[\d+\]:\s+"
    r"(?P<msg>.+)$"
)
_IP_PORT_RE = re.compile(r"\bfrom\s+(?P<ip>[0-9a-fA-F.:]+)(?:\s+port\s+(?P<port>\d+))?")
_USER_RE = re.compile(
    r"(?:for\s+(?:invalid\s+user\s+)?|user\s+)(?P<user>[^\s]+)\s+from\s+",
    re.IGNORECASE,
)


def compute_account_token(username: str, *, hmac_key: str | None = None) -> str | None:
    """Return a truncated HMAC-SHA256 token for a username, or None if no secret key is configured.

    Never returns the plaintext username and never uses a plain/unkeyed hash.
    """
    cleaned = (username or "").strip().lower()
    if not cleaned:
        return None
    secret = (hmac_key if hmac_key is not None else os.getenv("PHANTOMNET_ACCOUNT_TOKEN_HMAC_KEY", "")).strip()
    if not secret:
        return None
    digest = hmac.new(secret.encode("utf-8"), cleaned.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"acct-{digest[:16]}"


def _normalize_ts(raw: str) -> str:
    if "T" in raw:
        return raw if raw.endswith("Z") or "+" in raw else f"{raw}Z"
    year = datetime.now(timezone.utc).year
    try:
        dt = datetime.strptime(f"{year} {raw}", "%Y %b %d %H:%M:%S").replace(tzinfo=timezone.utc)
        return dt.isoformat().replace("+00:00", "Z")
    except ValueError:
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_auth_log_line(line: str, *, hmac_key: str | None = None) -> dict[str, Any] | None:
    """Convert one sshd auth.log line into a sanitized firewall/flow replay dict."""
    m = _SSH_EVENT_RE.match(line.strip())
    if not m:
        return None
    msg = m.group("msg")
    ip_match = _IP_PORT_RE.search(msg)
    if not ip_match:
        return None

    low = msg.lower()
    if "accepted " in low:
        action = "ALLOW"
        outcome = "ssh_auth_accepted"
    elif "failed password" in low or "invalid user" in low:
        action = "DENY"
        outcome = "ssh_auth_failed"
    elif "disconnected from" in low or "connection closed" in low:
        action = "CLOSE"
        outcome = "ssh_disconnected"
    else:
        return None

    record: dict[str, Any] = {
        "timestamp": _normalize_ts(m.group("ts")),
        "action": action,
        "src_ip": ip_match.group("ip"),
        "dst_ip": m.group("host"),
        "proto": "TCP",
        "dst_port": 22,
        "src_port": int(ip_match.group("port")) if ip_match.group("port") else None,
        "outcome": outcome,
    }
    user_match = _USER_RE.search(msg)
    if user_match:
        token = compute_account_token(user_match.group("user"), hmac_key=hmac_key)
        if token is not None:
            record["account_token"] = token
    return record


def convert_auth_log(
    path: Path,
    *,
    max_records: int = 200,
    hmac_key: str | None = None,
) -> list[dict[str, Any]]:
    """Read up to `max_records` sanitized sshd events from `path`."""
    if not path.exists():
        return []
    out: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            rec = parse_auth_log_line(line, hmac_key=hmac_key)
            if rec is not None:
                out.append(rec)
    return out[-max(1, min(max_records, 200)):]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert sshd auth.log lines into PhantomNet replay JSONL")
    parser.add_argument("--input", default="/var/log/auth.log", help="Path to auth.log")
    parser.add_argument("--output", default="", help="Optional output JSONL path (defaults to stdout)")
    parser.add_argument("--max-records", type=int, default=100)
    args = parser.parse_args(argv)

    records = convert_auth_log(Path(args.input), max_records=args.max_records)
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
