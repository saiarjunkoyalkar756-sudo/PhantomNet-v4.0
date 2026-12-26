# SPDX-License-Identifier: MIT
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
import ipaddress
import json
import re
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from backend_api.traffic_intel.models import NormalizedTrafficEvent

UNIFIED_SCHEMA_VERSION = "2.1.0"
MAX_UNIFIED_LINES = 500

_FIREWALL_DENY_ACTIONS = frozenset({"DROP", "DENY", "REJECT", "BLOCK"})
_EPOCH_RE = re.compile(r"^-?\d+(?:\.\d+)?$")
_SSH_USER_RE = re.compile(r"\bfor\s+(?:invalid user\s+)?([A-Za-z0-9._-]+)\s+from\s+([0-9a-fA-F.:]+)")
_SSH_TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2}))")
_WEB_RE = re.compile(
    r'^(?P<ip>[0-9a-fA-F.:]+)\s+\S+\s+\S+\s+\[(?P<ts>[^\]]+)\]\s+"(?P<method>[A-Z]+)\s+(?P<uri>\S+)\s+[^"]*"\s+(?P<status>\d{3})'
)


def _det_event_id(prefix: str, raw: str) -> str:
    return f"{prefix}-{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]}"


def _hmac_account_token(username: str, hmac_key: str) -> str:
    return hmac.new(hmac_key.encode("utf-8"), username.encode("utf-8"), hashlib.sha256).hexdigest()[:16]


def _is_rfc1918(ip_str: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    if addr.version == 4:
        first, second = addr.packed[0], addr.packed[1]
        return first == 10 or (first == 172 and 16 <= second <= 31) or (first == 192 and second == 168)
    return addr.is_private


def _normalize_zeek_ts(val: Any) -> str:
    if val is None or isinstance(val, bool):
        return ""
    if isinstance(val, (int, float)):
        try:
            return datetime.fromtimestamp(float(val), tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        except (ValueError, OSError, OverflowError):
            return ""
    s = str(val).strip()
    if not s or s == "-":
        return ""
    if _EPOCH_RE.match(s):
        try:
            return datetime.fromtimestamp(float(s), tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        except (ValueError, OSError, OverflowError):
            return ""
    return s


def _normalize_web_ts(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    if "T" in s:
        return s
    try:
        dt = datetime.strptime(s, "%d/%b/%Y:%H:%M:%S %z")
        return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    except ValueError:
        return s


def _decode_zeek_separator(spec: str) -> str:
    if not spec:
        return "\t"
    decoded = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), spec)
    decoded = decoded.replace("\\t", "\t")
    return decoded if decoded else "\t"


def _clean_zeek_val(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, str):
        s = val.strip()
        if not s or s == "-":
            return None
        return s
    return val


def _safe_int(val: Any) -> int | None:
    cleaned = _clean_zeek_val(val)
    if cleaned is None or isinstance(cleaned, bool):
        return None
    try:
        parsed = float(cleaned)
        if parsed != parsed or parsed in (float("inf"), float("-inf")):
            return None
        return int(parsed)
    except (TypeError, ValueError, OverflowError):
        return None


def _is_zeek_true(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    s = str(_clean_zeek_val(val) or "").strip().lower()
    return s in {"t", "true", "1", "yes"}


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
    if src_ip == "-" or dst_ip == "-":
        return None
    try:
        port_num = int(dst_port)
    except ValueError:
        port_num = 0
    fw_action = action.upper()
    meta: dict[str, Any] = {
        "firewall_action": fw_action,
        "dest_port": port_num,
        "schema_version": UNIFIED_SCHEMA_VERSION,
    }
    if fw_action == "ALLOW":
        meta["action"] = "ALLOW"
    elif fw_action in _FIREWALL_DENY_ACTIONS:
        meta["action"] = "DENY"

    direction = "outbound" if len(parts) >= 17 and parts[16].upper() == "SEND" else "inbound"
    return NormalizedTrafficEvent(
        event_id=_det_event_id("pfw", raw),
        tenant_id=tenant_id,
        timestamp=f"{date_s}T{time_s}Z",
        source_id=src_ip,
        destination_id=dst_ip,
        protocol_label=proto.upper(),
        event_category="connection",
        direction=direction,
        metadata=meta,
        is_synthetic=True,
        provenance="offline_replay:firewall",
        scenario="v21_unified_replay",
    )


def parse_zeek_line(
    line: str,
    *,
    tenant_id: UUID,
    fields: list[str] | None = None,
    separator: str = "\t",
) -> NormalizedTrafficEvent | None:
    line_no_nl = str(line or "").rstrip("\r\n")
    raw = line_no_nl.strip()
    if not raw or raw.startswith("#"):
        return None

    obj: dict[str, Any]
    if raw.startswith("{"):
        try:
            loaded = json.loads(raw)
        except json.JSONDecodeError:
            return None
        if not isinstance(loaded, dict):
            return None
        obj = loaded
    else:
        if not fields:
            return None
        sep = separator if separator else "\t"
        cols = line_no_nl.split(sep)
        obj = {}
        for idx, field_name in enumerate(fields):
            if idx >= len(cols):
                break
            val = cols[idx]
            if val == "-" or val == "":
                continue
            obj[field_name] = val

    src_ip = str(_clean_zeek_val(obj.get("id.orig_h")) or _clean_zeek_val(obj.get("src_ip")) or "")
    dst_ip = str(_clean_zeek_val(obj.get("id.resp_h")) or _clean_zeek_val(obj.get("dst_ip")) or "")
    if not src_ip or not dst_ip:
        return None

    dest_port = _safe_int(obj.get("id.resp_p"))
    if dest_port is None:
        dest_port = _safe_int(obj.get("dest_port"))
    if dest_port is None:
        dest_port = 0

    meta: dict[str, Any] = {
        "dest_port": dest_port,
        "schema_version": UNIFIED_SCHEMA_VERSION,
    }
    service_val = _clean_zeek_val(obj.get("service"))
    if service_val is not None:
        meta["service"] = str(service_val)

    query_val = _clean_zeek_val(obj.get("query")) or _clean_zeek_val(obj.get("query_name"))
    if query_val is not None:
        q_str = str(query_val)
        meta["query"] = q_str
        meta["query_name"] = q_str

    qtype_val = _clean_zeek_val(obj.get("qtype_name")) or _clean_zeek_val(obj.get("query_type"))
    if qtype_val is not None:
        meta["query_type"] = str(qtype_val)

    rcode_val = _clean_zeek_val(obj.get("rcode_name")) or _clean_zeek_val(obj.get("rcode"))
    if rcode_val is not None:
        meta["rcode"] = str(rcode_val)

    bytes_sent = _safe_int(obj.get("orig_bytes"))
    if bytes_sent is None:
        bytes_sent = _safe_int(obj.get("bytes_sent"))
    if bytes_sent is not None:
        meta["bytes_sent"] = bytes_sent

    bytes_received = _safe_int(obj.get("resp_bytes"))
    if bytes_received is None:
        bytes_received = _safe_int(obj.get("bytes_received"))
    if bytes_received is not None:
        meta["bytes_received"] = bytes_received

    conn_state_val = _clean_zeek_val(obj.get("conn_state")) or _clean_zeek_val(obj.get("connection_state"))
    if conn_state_val is not None:
        meta["connection_state"] = str(conn_state_val)

    explicit_dir = str(_clean_zeek_val(obj.get("direction")) or "").lower()
    if explicit_dir in {"inbound", "outbound", "internal"}:
        direction = explicit_dir
    elif _is_zeek_true(obj.get("local_orig")) and not _is_zeek_true(obj.get("local_resp")):
        direction = "outbound"
    elif _is_rfc1918(src_ip) and not _is_rfc1918(dst_ip):
        direction = "outbound"
    else:
        direction = "inbound"

    proto_val = _clean_zeek_val(obj.get("proto"))
    return NormalizedTrafficEvent(
        event_id=_det_event_id("zeek", raw),
        tenant_id=tenant_id,
        timestamp=_normalize_zeek_ts(obj.get("ts")),
        source_id=src_ip,
        destination_id=dst_ip,
        protocol_label=str(proto_val or "TCP").upper(),
        event_category="protocol_observation" if query_val is not None else "connection",
        direction=direction,  # type: ignore[arg-type]
        metadata=meta,
        is_synthetic=True,
        provenance="offline_replay:zeek",
        scenario="v21_unified_replay",
    )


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
    method = m.group("method")
    uri = m.group("uri")
    status_code = int(m.group("status"))
    return NormalizedTrafficEvent(
        event_id=_det_event_id("web", raw),
        tenant_id=tenant_id,
        timestamp=_normalize_web_ts(m.group("ts")),
        source_id=m.group("ip"),
        destination_id=destination_id,
        protocol_label="HTTP",
        event_category="app_request",
        direction="inbound",
        metadata={
            "http_method": method,
            "request_path": uri,
            "http_status": status_code,
            "method": method,
            "uri": uri,
            "status": status_code,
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
    total_lines = sum(len(v) for v in (lines_by_source or {}).values() if isinstance(v, list))
    if total_lines > MAX_UNIFIED_LINES:
        raise ValueError(f"Unified replay batch exceeds maximum of {MAX_UNIFIED_LINES} lines.")

    parsers = {
        "ssh": lambda ln: parse_ssh_authlog_line(ln, tenant_id=tenant_id, hmac_key=hmac_key),
        "pfirewall": lambda ln: parse_pfirewall_line(ln, tenant_id=tenant_id),
        "web": lambda ln: parse_web_access_line(ln, tenant_id=tenant_id),
    }
    seen_ids: set[str] = set()
    events: list[NormalizedTrafficEvent] = []
    deduped = 0
    skipped = 0
    skipped_reasons: dict[str, int] = {}
    source_counts: dict[str, int] = {}

    def _record_skip(reason: str, count: int = 1) -> None:
        nonlocal skipped
        if count <= 0:
            return
        skipped += count
        skipped_reasons[reason] = skipped_reasons.get(reason, 0) + count

    for src_name, raw_lines in (lines_by_source or {}).items():
        if src_name != "zeek" and src_name not in parsers:
            _record_skip("unknown_source", len(raw_lines or []))
            continue

        zeek_separator = "\t"
        zeek_fields: list[str] | None = None

        for ln in raw_lines or []:
            line_no_nl = str(ln or "").rstrip("\r\n")
            stripped = line_no_nl.strip()
            if not stripped:
                _record_skip("empty_line")
                continue

            if src_name == "zeek":
                if stripped.startswith("#"):
                    if stripped.startswith("#separator"):
                        spec = line_no_nl[len("#separator"):]
                        if spec.startswith(" "):
                            spec = spec[1:]
                        zeek_separator = _decode_zeek_separator(spec)
                    elif stripped.startswith("#fields"):
                        after_fields = line_no_nl[len("#fields"):]
                        if after_fields.startswith(zeek_separator):
                            after_fields = after_fields[len(zeek_separator):]
                        else:
                            after_fields = after_fields.lstrip()
                        parsed_fields = [f.strip() for f in after_fields.split(zeek_separator) if f.strip()]
                        if parsed_fields:
                            zeek_fields = parsed_fields
                    _record_skip("comment_or_header")
                    continue
                ev = parse_zeek_line(
                    ln,
                    tenant_id=tenant_id,
                    fields=zeek_fields,
                    separator=zeek_separator,
                )
            else:
                if stripped.startswith("#"):
                    _record_skip("comment_or_header")
                    continue
                ev = parsers[src_name](ln)

            if ev is None:
                _record_skip("malformed_or_unmatched")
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
        "skipped_reasons": skipped_reasons,
        "source_counts": source_counts,
        "password_spraying_pseudonymization": "hmac_sha256" if hmac_key else "unavailable_missing_hmac_key",
        "is_synthetic": True,
        "enforcement_enabled": False,
    }
