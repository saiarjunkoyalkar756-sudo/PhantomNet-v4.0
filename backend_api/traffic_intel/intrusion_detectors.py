"""Stage 5 deterministic detection expansion (offline synthetic, defence-only).

Detectors:
  1. Web exploitation indicators (suspicious URI markers / 4xx-5xx probing bursts)
  2. Port-scanning bursts (distinct destination ports per source in window)
  3. Unusual outbound data transfer (byte volume threshold per source in window)
  4. Multi-stage attack-chain correlation across detectors

Rules decide detection (`ai_model_used=False`). Every finding cites real
`supporting_event_ids`. Log content is treated strictly as untrusted data.
`enforcement_enabled=False`, `enforcement_executed=False`, `is_simulated=True`.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from backend_api.traffic_intel.models import NormalizedTrafficEvent
from backend_api.traffic_intel.ssh_detection import SshDetectionConfig, detect_ssh_incidents

DETECTOR_VERSION = "intrusion-detectors-v1.0.0"

_WEB_EXPLOIT_PATH_RE = re.compile(
    r"(?i)(\.\./|\.\.%2f|/etc/passwd|union\s+select|<script|cmd=|exec=|%3cscript|\bselect\b.*\bfrom\b)"
)


@dataclass(frozen=True)
class IntrusionDetectorConfig:
    """Configurable thresholds and windows for Stage 5 detectors."""

    web_probe_min_errors: int = 5
    web_probe_window_seconds: int = 120
    scan_min_distinct_ports: int = 8
    scan_window_seconds: int = 120
    exfil_bytes_threshold: int = 50_000_000  # 50 MB
    exfil_window_seconds: int = 300
    chain_window_seconds: int = 1800  # 30 minutes
    chain_min_distinct_stages: int = 2

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _parse_ts(value: str) -> datetime:
    raw = (value or "").strip()
    if not raw:
        return datetime.max.replace(tzinfo=timezone.utc)
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return datetime.max.replace(tzinfo=timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _stable_id(prefix: str, key: str) -> str:
    return f"{prefix}-{hashlib.sha256(key.encode('utf-8')).hexdigest()[:12]}"


def _int_val(meta: dict[str, Any], *keys: str) -> int:
    for k in keys:
        v = meta.get(k)
        if v is not None:
            try:
                return int(v)
            except (TypeError, ValueError):
                continue
    return 0


def detect_web_exploitation(
    events: list[NormalizedTrafficEvent],
    *,
    config: IntrusionDetectorConfig | None = None,
) -> list[dict[str, Any]]:
    cfg = config or IntrusionDetectorConfig()
    by_pair: dict[tuple[str, str], list[NormalizedTrafficEvent]] = defaultdict(list)
    for ev in events:
        meta = ev.metadata or {}
        if meta.get("http_method") or meta.get("http_status") or meta.get("request_path"):
            by_pair[(ev.source_id, ev.destination_id)].append(ev)

    findings: list[dict[str, Any]] = []
    for (src, dst), items in sorted(by_pair.items()):
        ordered = sorted(items, key=lambda e: (_parse_ts(e.timestamp), e.event_id))
        suspicious_path = [
            e for e in ordered
            if _WEB_EXPLOIT_PATH_RE.search(str((e.metadata or {}).get("request_path") or ""))
        ]
        error_probes = [
            e for e in ordered
            if _int_val(e.metadata or {}, "http_status") in {400, 401, 403, 404, 405, 500}
        ]

        matched: list[NormalizedTrafficEvent] = []
        reasons: list[str] = []
        if suspicious_path:
            matched.extend(suspicious_path)
            reasons.append(f"{len(suspicious_path)} request(s) contained suspicious URI indicator patterns")
        if len(error_probes) >= cfg.web_probe_min_errors:
            span = (_parse_ts(error_probes[-1].timestamp) - _parse_ts(error_probes[0].timestamp)).total_seconds()
            if span <= cfg.web_probe_window_seconds:
                matched.extend(error_probes)
                reasons.append(f"{len(error_probes)} HTTP error responses within {int(span)}s")

        if matched:
            uniq = {e.event_id: e for e in matched}
            eids = sorted(uniq.keys())
            findings.append({
                "finding_id": _stable_id("fnd-web", f"{src}|{dst}|{eids[0]}"),
                "label": "web_exploitation_indicators",
                "stage": "initial_access_web",
                "severity": "high" if suspicious_path else "medium",
                "compromise_suspected": False,
                "source_id": src,
                "destination_id": dst,
                "reason": "; ".join(reasons) + " (metadata indicator only, not confirmed exploit).",
                "supporting_event_ids": eids,
                "rule_version": DETECTOR_VERSION,
                "ai_model_used": False,
                "is_simulated": True,
                "enforcement_enabled": False,
                "enforcement_executed": False,
            })
    return findings


def detect_port_scanning(
    events: list[NormalizedTrafficEvent],
    *,
    config: IntrusionDetectorConfig | None = None,
) -> list[dict[str, Any]]:
    cfg = config or IntrusionDetectorConfig()
    by_pair: dict[tuple[str, str], list[tuple[NormalizedTrafficEvent, int]]] = defaultdict(list)
    for ev in events:
        port = _int_val(ev.metadata or {}, "dest_port", "dst_port", "id.resp_p")
        if port > 0:
            by_pair[(ev.source_id, ev.destination_id)].append((ev, port))

    findings: list[dict[str, Any]] = []
    for (src, dst), items in sorted(by_pair.items()):
        ordered = sorted(items, key=lambda pair: (_parse_ts(pair[0].timestamp), pair[0].event_id))
        t0 = _parse_ts(ordered[0][0].timestamp)
        in_win = [(ev, p) for ev, p in ordered if (_parse_ts(ev.timestamp) - t0).total_seconds() <= cfg.scan_window_seconds]
        ports = sorted({p for _, p in in_win})
        if len(ports) >= cfg.scan_min_distinct_ports:
            eids = [ev.event_id for ev, _ in in_win]
            findings.append({
                "finding_id": _stable_id("fnd-scan", f"{src}|{dst}|{eids[0]}"),
                "label": "port_scan_burst",
                "stage": "reconnaissance",
                "severity": "medium",
                "compromise_suspected": False,
                "source_id": src,
                "destination_id": dst,
                "distinct_port_count": len(ports),
                "reason": f"Source {src} touched {len(ports)} distinct ports on {dst} within {cfg.scan_window_seconds}s.",
                "supporting_event_ids": eids,
                "rule_version": DETECTOR_VERSION,
                "ai_model_used": False,
                "is_simulated": True,
                "enforcement_enabled": False,
                "enforcement_executed": False,
            })
    return findings


def detect_unusual_outbound_transfer(
    events: list[NormalizedTrafficEvent],
    *,
    config: IntrusionDetectorConfig | None = None,
) -> list[dict[str, Any]]:
    cfg = config or IntrusionDetectorConfig()
    by_src: dict[str, list[tuple[NormalizedTrafficEvent, int]]] = defaultdict(list)
    for ev in events:
        if ev.direction not in {"outbound", "internal", "inbound"}:
            continue
        b_sent = _int_val(ev.metadata or {}, "bytes_sent", "orig_bytes")
        if b_sent > 0 and ev.direction == "outbound":
            by_src[ev.source_id].append((ev, b_sent))

    findings: list[dict[str, Any]] = []
    for src, items in sorted(by_src.items()):
        ordered = sorted(items, key=lambda pair: (_parse_ts(pair[0].timestamp), pair[0].event_id))
        t0 = _parse_ts(ordered[0][0].timestamp)
        in_win = [(ev, b) for ev, b in ordered if (_parse_ts(ev.timestamp) - t0).total_seconds() <= cfg.exfil_window_seconds]
        total_bytes = sum(b for _, b in in_win)
        if total_bytes >= cfg.exfil_bytes_threshold:
            eids = [ev.event_id for ev, _ in in_win]
            dsts = sorted({ev.destination_id for ev, _ in in_win})
            findings.append({
                "finding_id": _stable_id("fnd-exfil", f"{src}|{eids[0]}"),
                "label": "unusual_outbound_transfer",
                "stage": "exfiltration",
                "severity": "high",
                "compromise_suspected": False,
                "source_id": src,
                "destination_id": dsts[0],
                "bytes_sent_total": total_bytes,
                "reason": f"Outbound transfer of {total_bytes} bytes from {src} exceeded threshold {cfg.exfil_bytes_threshold} within {cfg.exfil_window_seconds}s.",
                "supporting_event_ids": eids,
                "rule_version": DETECTOR_VERSION,
                "ai_model_used": False,
                "is_simulated": True,
                "enforcement_enabled": False,
                "enforcement_executed": False,
            })
    return findings


def correlate_attack_chains(
    events: list[NormalizedTrafficEvent],
    *,
    ssh_config: SshDetectionConfig | None = None,
    config: IntrusionDetectorConfig | None = None,
) -> dict[str, Any]:
    """Run all Stage 5 detectors + SSH detector and correlate multi-stage chains."""
    cfg = config or IntrusionDetectorConfig()
    ssh = detect_ssh_incidents(events, config=ssh_config)
    web = detect_web_exploitation(events, config=cfg)
    scans = detect_port_scanning(events, config=cfg)
    exfil = detect_unusual_outbound_transfer(events, config=cfg)

    all_findings: list[dict[str, Any]] = []
    for inc in ssh["incidents"]:
        all_findings.append({
            "finding_id": inc["incident_id"],
            "label": inc["label"],
            "stage": "credential_access",
            "severity": inc["severity"],
            "compromise_suspected": inc["compromise_suspected"],
            "source_id": inc["source_id"],
            "destination_id": inc["destination_id"],
            "supporting_event_ids": list(inc["supporting_event_ids"]),
        })
    all_findings.extend(web)
    all_findings.extend(scans)
    all_findings.extend(exfil)

    by_actor_or_target: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for f in all_findings:
        by_actor_or_target[f["source_id"]].append(f)

    chains: list[dict[str, Any]] = []
    events_by_id = {e.event_id: e for e in events}
    for src, group in sorted(by_actor_or_target.items()):
        stages = sorted({f["stage"] for f in group})
        if len(stages) < cfg.chain_min_distinct_stages:
            continue
        eids = sorted({eid for f in group for eid in f.get("supporting_event_ids", []) if eid in events_by_id})
        ts_list = sorted(_parse_ts(events_by_id[eid].timestamp) for eid in eids)
        if not ts_list:
            continue
        span = (ts_list[-1] - ts_list[0]).total_seconds()
        if span <= cfg.chain_window_seconds:
            chains.append({
                "chain_id": _stable_id("chain", f"{src}|{'|'.join(stages)}"),
                "label": "attack_chain_correlated",
                "severity": "critical" if any(f.get("compromise_suspected") or f["stage"] == "exfiltration" for f in group) else "high",
                "source_id": src,
                "stages": stages,
                "stage_count": len(stages),
                "span_seconds": int(span),
                "finding_ids": [f["finding_id"] for f in group],
                "supporting_event_ids": eids,
                "ai_model_used": False,
                "is_simulated": True,
                "enforcement_enabled": False,
                "enforcement_executed": False,
            })

    return {
        "detector_version": DETECTOR_VERSION,
        "config": cfg.to_dict(),
        "ssh_incident_count": len(ssh["incidents"]),
        "web_finding_count": len(web),
        "scan_finding_count": len(scans),
        "exfil_finding_count": len(exfil),
        "chain_count": len(chains),
        "findings": all_findings,
        "chains": chains,
        "ai_model_used": False,
        "is_simulated": True,
        "enforcement_enabled": False,
        "enforcement_executed": False,
    }
