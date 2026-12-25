"""Read-only offline telemetry & log replay parser (zero live sniffing or blocking).

Normalizes operator-exported JSON/JSONL records (nginx, Suricata EVE, Zeek,
firewall, or generic flow metadata) into PhantomNet's canonical
`SyntheticTrafficEventInput` schema for analysis through the existing
`traffic_intel` pipeline.

Safety guarantees:
  - No live packet capture, socket sniffing, or external network access.
  - Drops/scrubs sensitive fields (Authorization, Cookie, passwords, tokens, raw bodies).
  - Never executes containment or blocking (`enforcement_executed=False`).
  - Strictly bounded batch size (max 200 records).
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Literal

from backend_api.gateway_service.llm_client import scrub_sensitive_text
from backend_api.traffic_intel.models import SyntheticTrafficEventInput

ReplayFormat = Literal["auto", "nginx", "suricata", "zeek", "firewall", "generic"]

MAX_REPLAY_RECORDS = 200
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


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _safe_str(val: Any, default: str, max_len: int = 128) -> str:
    text = str(val or "").strip()
    if not text:
        return default
    return scrub_sensitive_text(text)[:max_len]


def _scrub_metadata(raw: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for k, v in raw.items():
        if str(k).strip().lower() in _SENSITIVE_KEYS:
            continue
        if isinstance(v, str):
            cleaned[str(k)[:64]] = scrub_sensitive_text(v)[:256]
        elif isinstance(v, (int, float, bool)) or v is None:
            cleaned[str(k)[:64]] = v
    return cleaned


def _detect_format(rec: dict[str, Any]) -> str:
    if "event_type" in rec and ("src_ip" in rec or "dest_ip" in rec):
        return "suricata"
    if "id.orig_h" in rec or "id.resp_h" in rec:
        return "zeek"
    if "request_method" in rec or ("method" in rec and "status" in rec):
        return "nginx"
    if "action" in rec and ("src" in rec or "src_ip" in rec) and ("dst" in rec or "dst_ip" in rec):
        return "firewall"
    return "generic"


def _stable_event_id(fmt: str, idx: int, rec: dict[str, Any]) -> str:
    digest = hashlib.sha256(
        f"{fmt}|{idx}|{json.dumps(rec, sort_keys=True, default=str)[:512]}".encode("utf-8")
    ).hexdigest()[:12]
    return f"rep-{fmt}-{digest}"


def parse_replay_records(
    records: list[dict[str, Any]],
    *,
    source_format: ReplayFormat = "auto",
) -> tuple[list[SyntheticTrafficEventInput], list[dict[str, Any]]]:
    """Convert exported JSON log dicts into canonical traffic-intelligence inputs.

    Returns `(accepted_events, rejected_records)` so invalid data never silently
    becomes a valid security finding.
    """
    if len(records) > MAX_REPLAY_RECORDS:
        raise ValueError(f"Replay batch exceeds maximum of {MAX_REPLAY_RECORDS} records.")

    accepted: list[SyntheticTrafficEventInput] = []
    rejected: list[dict[str, Any]] = []

    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            rejected.append({"index": idx, "reason": "record_not_object"})
            continue

        fmt = _detect_format(rec) if source_format == "auto" else source_format
        try:
            if fmt == "suricata":
                src = _safe_str(rec.get("src_ip"), "unknown-src")
                dst = _safe_str(rec.get("dest_ip"), "unknown-dst")
                proto = _safe_str(rec.get("app_proto") or rec.get("proto") or "TCP", "TCP", 32).upper()
                ts = _safe_str(rec.get("timestamp"), _now_iso(), 64)
                meta = _scrub_metadata({
                    "suricata_event_type": rec.get("event_type"),
                    "src_port": rec.get("src_port"),
                    "dest_port": rec.get("dest_port"),
                    "signature": (rec.get("alert") or {}).get("signature") if isinstance(rec.get("alert"), dict) else None,
                    "query_name": (rec.get("dns") or {}).get("rrname") if isinstance(rec.get("dns"), dict) else None,
                    "query_type": (rec.get("dns") or {}).get("rrtype") if isinstance(rec.get("dns"), dict) else None,
                    "rcode": (rec.get("dns") or {}).get("rcode") if isinstance(rec.get("dns"), dict) else None,
                })
                category = "protocol_observation" if proto in {"DNS", "TLS", "HTTP"} else "connection"

            elif fmt == "zeek":
                src = _safe_str(rec.get("id.orig_h"), "unknown-src")
                dst = _safe_str(rec.get("id.resp_h"), "unknown-dst")
                proto = _safe_str(rec.get("service") or rec.get("proto") or "TCP", "TCP", 32).upper()
                raw_ts = rec.get("ts")
                if isinstance(raw_ts, (int, float)):
                    ts = datetime.fromtimestamp(float(raw_ts), tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
                else:
                    ts = _safe_str(raw_ts, _now_iso(), 64)
                meta = _scrub_metadata({
                    "connection_state": rec.get("conn_state"),
                    "service": rec.get("service"),
                    "dest_port": rec.get("id.resp_p"),
                    "duration": rec.get("duration"),
                    "bytes_sent": rec.get("orig_bytes"),
                    "bytes_received": rec.get("resp_bytes"),
                    "packets_sent": rec.get("orig_pkts"),
                    "packets_received": rec.get("resp_pkts"),
                    "query_name": rec.get("query"),
                    "query_type": rec.get("qtype_name"),
                    "rcode": rec.get("rcode_name"),
                })
                category = "protocol_observation" if proto in {"DNS", "TLS", "HTTP", "SSL"} else "connection"

            elif fmt == "nginx":
                src = _safe_str(rec.get("remote_addr") or rec.get("client_ip"), "unknown-client")
                dst = _safe_str(rec.get("host") or rec.get("server_name"), "web-service")
                proto = _safe_str(rec.get("scheme") or "HTTPS", "HTTPS", 32).upper()
                ts = _safe_str(rec.get("time_iso8601") or rec.get("timestamp"), _now_iso(), 64)
                meta = _scrub_metadata({
                    "http_method": rec.get("request_method") or rec.get("method"),
                    "http_status": rec.get("status"),
                    "request_path": rec.get("request_uri") or rec.get("path") or rec.get("uri"),
                    "bytes_sent": rec.get("bytes_sent") or rec.get("orig_bytes"),
                    "bytes_received": rec.get("body_bytes_sent"),
                    "duration": rec.get("request_time"),
                })
                category = "app_request"

            elif fmt == "firewall":
                src = _safe_str(rec.get("src_ip") or rec.get("src"), "unknown-src")
                dst = _safe_str(rec.get("dst_ip") or rec.get("dst"), "unknown-dst")
                proto = _safe_str(rec.get("proto") or rec.get("protocol") or "TCP", "TCP", 32).upper()
                ts = _safe_str(rec.get("timestamp") or rec.get("ts"), _now_iso(), 64)
                meta = _scrub_metadata({
                    "firewall_action": rec.get("action"),
                    "dest_port": rec.get("dst_port") or rec.get("dport"),
                    "src_port": rec.get("src_port") or rec.get("sport"),
                    "outcome": rec.get("outcome"),
                    "account_token": rec.get("account_token"),
                    "note": rec.get("note"),
                })
                category = "connection"

            else:
                src = _safe_str(rec.get("source_id") or rec.get("src_ip") or rec.get("src"), "")
                dst = _safe_str(rec.get("destination_id") or rec.get("dst_ip") or rec.get("dst"), "")
                if not src or not dst:
                    rejected.append({"index": idx, "reason": "missing_source_or_destination"})
                    continue
                proto = _safe_str(rec.get("protocol_label") or rec.get("protocol") or "HTTPS", "HTTPS", 32).upper()
                ts = _safe_str(rec.get("timestamp"), _now_iso(), 64)
                meta = _scrub_metadata(dict(rec.get("metadata") or {}))
                category = "app_request"

            ev = SyntheticTrafficEventInput(
                event_id=_safe_str(rec.get("event_id"), _stable_event_id(fmt, idx, rec), 128),
                timestamp=ts,
                source_id=src,
                destination_id=dst,
                protocol_label=proto,
                event_category=category,
                direction="inbound" if fmt in {"nginx", "firewall"} else "internal",
                metadata=meta,
                is_synthetic=True,
                provenance=f"offline_replay:{fmt}",
                scenario="offline_log_replay",
            )
            accepted.append(ev)
        except Exception as exc:
            rejected.append({"index": idx, "reason": scrub_sensitive_text(str(exc))[:160]})

    return accepted, rejected
