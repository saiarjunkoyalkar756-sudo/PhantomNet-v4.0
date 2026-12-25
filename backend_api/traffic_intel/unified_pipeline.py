"""PhantomNet V2.1 — Unified Offline Security Data & Detection Pipeline.

Converts sanitized, offline raw log lines from four canonical source formats
into deduplicated `NormalizedTrafficEvent` records ready for the existing
deterministic detectors and 9-agent defence core:
  - SSH `auth.log` (`offline_replay:auth`, optional HMAC-SHA256 `account_token`)
  - Windows `pfirewall.log` (`offline_replay:firewall`)
  - Zeek `conn`/`dns` JSON or TSV lines (`offline_replay:zeek`)
  - HTTP Common/Combined access logs (`offline_replay:web`)

Strictly offline & synthetic/sanitized replay only. Zero live sensors, zero
network calls, zero live enforcement.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from typing import Any
from uuid import UUID

from backend_api.traffic_intel.models import NormalizedTrafficEvent

UNIFIED_SCHEMA_VERSION = "2.1.0"

_SSH_USER_RE = re.compile(r"\bfor\s+(?:invalid user\s+)?([A-Za-z0-9._-]+)\s+from\s+([0-9a-fA-F.:]+)")
_SSH_TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2}))")
_WEB_RE = re.compile(
    r'^(?P<ip>[0-9a-fA-F.:]+)\s+\S+\s+\S+\s+\[(?P<ts>[^\]]+)\]\s+"(?P<method>[A-Z]+)\s+(?P<uri>\S+)\s+[^"]*"\s+(?P<status>\d{3})'
)


def _det_event_id(prefix: str, raw: str) -> str:
    return f"{prefix}-{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]}"


def _hmac_account_token(username: str, hmac_key: str) -> str:
    return hmac.new(hmac_key.encode("utf-8"), username.encode("utf-8"), hashlib.sha256).hexdigest()[:16]


def parse_ssh_authlog_line(
    line: str,
    *,
    tenant_id: UUID,
    hmac_key: str | None = None,
    destination_id: str = "host-ssh",
) -> NormalizedTrafficEvent | None:
    raw = str(line or "").strip()
    if not raw:
        return None
    low = raw.lower()
    # Always check "accepted " before "failed"/"invalid" so "Accepted password for invalid user ..." is accurate.
    if "accepted " in low:
        outcome = "ssh_auth_accepted"
    elif "failed password" in low or "invalid user" in low or "authentication failure" in low:
        outcome = "ssh_auth_failed"
    else:
        return None

    m_user = _SSH_USER_RE.search(raw)
    if not m_user:
        return None
    username, src_ip = m_user.group(1), m_user.group(2)
    m_ts = _SSH_TS_RE.search(raw)
    ts = m_ts.group(1) if m_ts else ""
    meta: dict[str, Any] = {"outcome": outcome, "dest_port": 22, "schema_version": UNIFIED_SCHEMA_VERSION}
    if hmac_key:
        meta["account_token"] = _hmac_account_token(username, hmac_key)

    return NormalizedTrafficEvent(
        event_id=_det_event_id("ssh", raw),
        tenant_id=tenant_id,
        timestamp=ts,
        source_id=src_ip,
        destination_id=destination_id,
        protocol_label="TCP",
        event_category="connection",
        direction="inbound",
        metadata=meta,
        is_synthetic=True,
        provenance="offline_replay:auth",
        scenario="v21_unified_replay",
    )


def parse_pfirewall_line(line: str, *, tenant_id: UUID) -> NormalizedTrafficEvent | None:
    raw = str(line or "").strip()
    if not raw or raw.startswith("#"):
        return None
    parts = raw.split()
    if len(parts) < 8:
        return None
    date_s, time_s, action, proto, src_ip, dst_ip, _src_port, dst_port = parts[:8]
    try:
        port_num = int(dst_port)
    except ValueError:
        port_num = 0
    return NormalizedTrafficEvent(
        event_id=_det_event_id("pfw", raw),
        tenant_id=tenant_id,
        timestamp=f"{date_s}T{time_s}Z",
        source_id=src_ip,
        destination_id=dst_ip,
        protocol_label=proto.upper(),
        event_category="connection",
        direction="inbound",
        metadata={
            "firewall_action": action.upper(),
            "dest_port": port_num,
            "schema_version": UNIFIED_SCHEMA_VERSION,
        },
        is_synthetic=True,
        provenance="offline_replay:firewall",
        scenario="v21_unified_replay",
    )


def parse_zeek_line(line: str, *, tenant_id: UUID) -> NormalizedTrafficEvent | None:
    raw = str(line or "").strip()
    if not raw or raw.startswith("#"):
        return None
    if raw.startswith("{"):
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            return None
        src_ip = str(obj.get("id.orig_h") or obj.get("src_ip") or "")
        dst_ip = str(obj.get("id.resp_h") or obj.get("dst_ip") or "")
        if not src_ip or not dst_ip:
            return None
        meta: dict[str, Any] = {
            "dest_port": int(obj.get("id.resp_p") or obj.get("dest_port") or 0),
            "schema_version": UNIFIED_SCHEMA_VERSION,
        }
        if obj.get("service"):
            meta["service"] = str(obj["service"])
        if obj.get("query"):
            meta["query"] = str(obj["query"])
        return NormalizedTrafficEvent(
            event_id=_det_event_id("zeek", raw),
            tenant_id=tenant_id,
            timestamp=str(obj.get("ts") or ""),
            source_id=src_ip,
            destination_id=dst_ip,
            protocol_label=str(obj.get("proto") or "TCP").upper(),
            event_category="protocol_observation" if obj.get("query") else "connection",
            direction="inbound",
            metadata=meta,
            is_synthetic=True,
            provenance="offline_replay:zeek",
            scenario="v21_unified_replay",
        )
    return None


def parse_web_access_line(
    line: str,
    *,
    tenant_id: UUID,
    destination_id: str = "host-web",
) -> NormalizedTrafficEvent | None:
    raw = str(line or "").strip()
    if not raw:
        return None
    m = _WEB_RE.match(raw)
    if not m:
        return None
    return NormalizedTrafficEvent(
        event_id=_det_event_id("web", raw),
        tenant_id=tenant_id,
        timestamp=m.group("ts"),
        source_id=m.group("ip"),
        destination_id=destination_id,
        protocol_label="HTTP",
        event_category="app_request",
        direction="inbound",
        metadata={
            "method": m.group("method"),
            "uri": m.group("uri"),
            "status": int(m.group("status")),
            "dest_port": 80,
            "schema_version": UNIFIED_SCHEMA_VERSION,
        },
        is_synthetic=True,
        provenance="offline_replay:web",
        scenario="v21_unified_replay",
    )


def ingest_unified_offline_lines(
    lines_by_source: dict[str, list[str]],
    *,
    tenant_id: UUID,
    hmac_key: str | None = None,
) -> dict[str, Any]:
    """Parse and deterministically deduplicate offline raw log lines across all 4 sources."""
    parsers = {
        "ssh": lambda ln: parse_ssh_authlog_line(ln, tenant_id=tenant_id, hmac_key=hmac_key),
        "pfirewall": lambda ln: parse_pfirewall_line(ln, tenant_id=tenant_id),
        "zeek": lambda ln: parse_zeek_line(ln, tenant_id=tenant_id),
        "web": lambda ln: parse_web_access_line(ln, tenant_id=tenant_id),
    }
    seen_ids: set[str] = set()
    events: list[NormalizedTrafficEvent] = []
    deduped = 0
    skipped = 0
    source_counts: dict[str, int] = {}

    for src_name, raw_lines in (lines_by_source or {}).items():
        fn = parsers.get(src_name)
        if fn is None:
            skipped += len(raw_lines or [])
            continue
        for ln in raw_lines or []:
            ev = fn(ln)
            if ev is None:
                skipped += 1
                continue
            if ev.event_id in seen_ids:
                deduped += 1
                continue
            seen_ids.add(ev.event_id)
            events.append(ev)
            source_counts[ev.provenance] = source_counts.get(ev.provenance, 0) + 1

    return {
        "schema_version": UNIFIED_SCHEMA_VERSION,
        "events": events,
        "total_events": len(events),
        "deduplicated_count": deduped,
        "skipped_count": skipped,
        "source_counts": source_counts,
        "password_spraying_pseudonymization": "hmac_sha256" if hmac_key else "unavailable_missing_hmac_key",
        "is_synthetic": True,
        "enforcement_enabled": False,
    }
