"""Layer 1: Lightweight ML Behavioral Detection, Entity Risk Scoring & Anomaly Spotting."""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
import math
from threading import Lock
from typing import Any

from backend_api.networking.telemetry_analyzer import shannon_entropy
from backend_api.siem_ingest_service.rule_engine import NormalizedSiemEvent

_SUSPICIOUS_CMD_WEIGHTS: tuple[tuple[str, float, str], ...] = (
    ("powershell -enc", 0.45, "encoded_powershell"),
    ("-encodedcommand", 0.45, "encoded_powershell"),
    ("curl ", 0.30, "remote_fetch_curl"),
    ("wget ", 0.30, "remote_fetch_wget"),
    ("/dev/tcp/", 0.50, "bash_dev_tcp_reverse_shell"),
    ("nc -e", 0.50, "netcat_shell_exec"),
    ("base64 -d", 0.35, "base64_decode_exec"),
    ("certutil -urlcache", 0.45, "certutil_lolbin"),
    ("mshta ", 0.45, "mshta_lolbin"),
    ("python -c", 0.25, "inline_python_exec"),
)


@dataclass(frozen=True)
class BehavioralAnomalyFinding:
    """Behavioral anomaly score emitted for an event/entity without LLM latency."""

    tenant_id: str
    entity: str
    event_type: str
    anomaly_score: float  # 0.0 - 1.0
    entity_risk_score: int  # 0 - 100 cumulative RBA score
    severity: str  # info | low | medium | high | critical
    signals: tuple[str, ...] = field(default_factory=tuple)


class BehavioralAnomalyDetector:
    """Tenant-scoped statistical & heuristic behavioral anomaly detector (pure stdlib)."""

    def __init__(self, max_history: int = 200) -> None:
        self._lock = Lock()
        self._max_history = max_history
        self._entity_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self._entity_risk: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        self._seen_ja3: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self._recent_anomalies: dict[str, deque[dict[str, Any]]] = defaultdict(
            lambda: deque(maxlen=200)
        )

    def score_events(self, events: list[NormalizedSiemEvent]) -> list[BehavioralAnomalyFinding]:
        findings: list[BehavioralAnomalyFinding] = []
        if not events:
            return findings

        batch_counts: dict[str, int] = defaultdict(int)
        for ev in events:
            ent = str(ev.src_ip or ev.actor or ev.attributes.get("hostname") or "unknown")
            batch_counts[ent] += 1

        for ev in events:
            tid = ev.tenant_id
            entity = str(ev.src_ip or ev.actor or ev.attributes.get("hostname") or "unknown")
            attrs = ev.attributes or {}
            score = 0.0
            signals: list[str] = []

            with self._lock:
                self._entity_counts[tid][entity] += 1
                hist_vals = list(self._entity_counts[tid].values())
                mean = sum(hist_vals) / max(1, len(hist_vals))
                variance = sum((v - mean) ** 2 for v in hist_vals) / max(1, len(hist_vals))
                std = math.sqrt(variance) if variance > 0 else 1.0
                zscore = (self._entity_counts[tid][entity] - mean) / max(std, 1.0)
                if len(hist_vals) >= 3 and zscore >= 2.0 and batch_counts[entity] >= 3:
                    score += min(0.4, 0.15 * zscore)
                    signals.append(f"entity_burst_zscore:{zscore:.2f}")

                ja3 = attrs.get("ja3_hash")
                if ja3:
                    ja3_s = str(ja3).lower()
                    seen_n = self._seen_ja3[tid][ja3_s]
                    self._seen_ja3[tid][ja3_s] = seen_n + 1
                    if seen_n == 0:
                        score += 0.25
                        signals.append(f"first_seen_ja3:{ja3_s[:12]}")

            dns_query = str(attrs.get("dns_query") or "")
            if dns_query:
                lead_label = dns_query.split(".")[0]
                ent = shannon_entropy(lead_label)
                if ent >= 3.6 or len(lead_label) >= 30:
                    score += 0.45
                    signals.append(f"high_entropy_dns:{ent:.2f}")

            cmdline = str(attrs.get("cmdline") or ev.message or "").lower()
            for pat, weight, label in _SUSPICIOUS_CMD_WEIGHTS:
                if pat in cmdline:
                    score += weight
                    signals.append(label)

            if ev.event_type == "fim_change":
                score += 0.55 if ev.severity == "critical" else 0.35
                signals.append(f"fim_integrity_drift:{attrs.get('path', 'unknown')}")

            if "failed password" in ev.message.lower() or ev.event_type == "windows_failed_logon":
                score += 0.20
                signals.append("auth_failure_signal")

            bounded = round(min(1.0, score), 3)
            with self._lock:
                prev_risk = self._entity_risk[tid][entity]
                new_risk = min(100.0, prev_risk * 0.85 + bounded * 45.0)
                self._entity_risk[tid][entity] = new_risk

            if bounded >= 0.35:
                sev = "critical" if bounded >= 0.8 else "high" if bounded >= 0.6 else "medium"
                finding = BehavioralAnomalyFinding(
                    tenant_id=tid,
                    entity=entity,
                    event_type=ev.event_type,
                    anomaly_score=bounded,
                    entity_risk_score=int(round(new_risk)),
                    severity=sev,
                    signals=tuple(signals),
                )
                findings.append(finding)
                with self._lock:
                    self._recent_anomalies[tid].appendleft(
                        {
                            "entity": finding.entity,
                            "event_type": finding.event_type,
                            "anomaly_score": finding.anomaly_score,
                            "entity_risk_score": finding.entity_risk_score,
                            "severity": finding.severity,
                            "signals": list(finding.signals),
                        }
                    )
        return findings

    def list_anomalies(self, tenant_id: str, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._recent_anomalies.get(tenant_id, ()))[:limit]

    def get_entity_risk(self, tenant_id: str, entity: str) -> int:
        with self._lock:
            return int(round(self._entity_risk.get(tenant_id, {}).get(entity, 0.0)))
