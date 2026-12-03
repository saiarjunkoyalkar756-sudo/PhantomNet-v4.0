"""Enterprise networking-layer telemetry analyzer.

Provides deterministic, low-latency detection for:
1. C2 periodic beaconing via inter-arrival interval jitter analysis.
2. DNS tunneling via Shannon entropy, label length, and NXDOMAIN ratios.
3. East-West micro-segmentation policy violations across network zones.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable, Sequence


@dataclass(frozen=True)
class FlowRecord:
    """Normalized NetFlow/IPFIX/Zeek connection observation."""

    tenant_id: str
    src_ip: str
    dst_ip: str
    dst_port: int
    protocol: str
    timestamp: datetime
    bytes_sent: int = 0
    bytes_received: int = 0
    src_zone: str = "internal"
    dst_zone: str = "external"


@dataclass(frozen=True)
class DnsQueryRecord:
    """Normalized DNS query observation."""

    tenant_id: str
    src_ip: str
    query_name: str
    record_type: str = "A"
    rcode: str = "NOERROR"
    timestamp: datetime | None = None


@dataclass(frozen=True)
class SegmentationRule:
    """Allowed East-West traffic policy between network zones."""

    src_zone: str
    dst_zone: str
    allowed_ports: frozenset[int] = field(default_factory=frozenset)


@dataclass(frozen=True)
class NetworkFinding:
    """Structured finding emitted by the network telemetry analyzer."""

    tenant_id: str
    finding_type: str
    severity: str
    confidence: float
    src_ip: str
    target: str
    mitre_technique: str
    summary: str
    evidence: dict[str, object]


def shannon_entropy(value: str) -> float:
    """Calculate Shannon entropy in bits per character."""
    if not value:
        return 0.0
    counts = Counter(value)
    length = len(value)
    return -sum((count / length) * math.log2(count / length) for count in counts.values())


class NetworkTelemetryAnalyzer:
    """Detects C2 beaconing, DNS tunneling, and East-West segmentation violations."""

    def __init__(
        self,
        *,
        beacon_min_samples: int = 5,
        beacon_max_cv: float = 0.20,
        dns_entropy_threshold: float = 3.6,
        dns_label_length_threshold: int = 36,
        nxdomain_ratio_threshold: float = 0.60,
        nxdomain_min_queries: int = 5,
        segmentation_rules: Sequence[SegmentationRule] | None = None,
    ) -> None:
        self.beacon_min_samples = beacon_min_samples
        self.beacon_max_cv = beacon_max_cv
        self.dns_entropy_threshold = dns_entropy_threshold
        self.dns_label_length_threshold = dns_label_length_threshold
        self.nxdomain_ratio_threshold = nxdomain_ratio_threshold
        self.nxdomain_min_queries = nxdomain_min_queries
        self.segmentation_rules = list(segmentation_rules or [])

    def detect_c2_beaconing(self, flows: Iterable[FlowRecord]) -> list[NetworkFinding]:
        """Identify periodic C2-like connections using inter-arrival coefficient of variation."""
        grouped: dict[tuple[str, str, str, int], list[datetime]] = defaultdict(list)
        for flow in flows:
            key = (flow.tenant_id, flow.src_ip, flow.dst_ip, flow.dst_port)
            grouped[key].append(flow.timestamp)

        findings: list[NetworkFinding] = []
        for (tenant_id, src_ip, dst_ip, dst_port), timestamps in grouped.items():
            if len(timestamps) < self.beacon_min_samples:
                continue
            ordered = sorted(timestamps)
            intervals = [
                (ordered[idx] - ordered[idx - 1]).total_seconds()
                for idx in range(1, len(ordered))
            ]
            intervals = [delta for delta in intervals if delta > 0]
            if len(intervals) < self.beacon_min_samples - 1:
                continue

            mean_interval = sum(intervals) / len(intervals)
            if mean_interval <= 0:
                continue
            variance = sum((delta - mean_interval) ** 2 for delta in intervals) / len(intervals)
            cv = math.sqrt(variance) / mean_interval
            if cv <= self.beacon_max_cv:
                confidence = round(max(0.5, min(0.99, 1.0 - cv)), 3)
                findings.append(
                    NetworkFinding(
                        tenant_id=tenant_id,
                        finding_type="c2_beaconing",
                        severity="high",
                        confidence=confidence,
                        src_ip=src_ip,
                        target=f"{dst_ip}:{dst_port}",
                        mitre_technique="T1071.001",
                        summary=(
                            f"Periodic beaconing detected from {src_ip} to {dst_ip}:{dst_port} "
                            f"(mean={mean_interval:.2f}s, cv={cv:.3f})"
                        ),
                        evidence={
                            "sample_count": len(ordered),
                            "mean_interval_seconds": round(mean_interval, 3),
                            "coefficient_of_variation": round(cv, 4),
                        },
                    )
                )
        return findings

    def detect_dns_tunneling(self, queries: Iterable[DnsQueryRecord]) -> list[NetworkFinding]:
        """Detect high-entropy/long-label DNS tunneling and DGA-style NXDOMAIN bursts."""
        findings: list[NetworkFinding] = []
        nx_stats: dict[tuple[str, str], list[str]] = defaultdict(list)

        for query in queries:
            nx_stats[(query.tenant_id, query.src_ip)].append(query.rcode.upper())
            labels = [lbl for lbl in query.query_name.rstrip(".").split(".") if lbl]
            if len(labels) < 3:
                continue
            subdomain = ".".join(labels[:-2])
            entropy = shannon_entropy(subdomain)
            max_label_len = max(len(lbl) for lbl in labels[:-2])

            if entropy >= self.dns_entropy_threshold or max_label_len >= self.dns_label_length_threshold:
                findings.append(
                    NetworkFinding(
                        tenant_id=query.tenant_id,
                        finding_type="dns_tunneling",
                        severity="high",
                        confidence=0.88 if entropy >= self.dns_entropy_threshold else 0.78,
                        src_ip=query.src_ip,
                        target=query.query_name,
                        mitre_technique="T1071.004",
                        summary=(
                            f"Suspicious DNS tunneling query from {query.src_ip} "
                            f"(entropy={entropy:.2f}, max_label={max_label_len})"
                        ),
                        evidence={
                            "query_name": query.query_name,
                            "record_type": query.record_type,
                            "subdomain_entropy": round(entropy, 3),
                            "max_label_length": max_label_len,
                        },
                    )
                )

        for (tenant_id, src_ip), rcodes in nx_stats.items():
            if len(rcodes) < self.nxdomain_min_queries:
                continue
            nx_count = sum(1 for code in rcodes if code == "NXDOMAIN")
            ratio = nx_count / len(rcodes)
            if ratio >= self.nxdomain_ratio_threshold:
                findings.append(
                    NetworkFinding(
                        tenant_id=tenant_id,
                        finding_type="dns_dga_nxdomain_burst",
                        severity="medium",
                        confidence=round(min(0.95, ratio), 3),
                        src_ip=src_ip,
                        target="dns-resolver",
                        mitre_technique="T1568.002",
                        summary=(
                            f"High NXDOMAIN ratio ({nx_count}/{len(rcodes)}) from {src_ip} "
                            "consistent with DGA or DNS probe activity"
                        ),
                        evidence={
                            "total_queries": len(rcodes),
                            "nxdomain_count": nx_count,
                            "nxdomain_ratio": round(ratio, 3),
                        },
                    )
                )
        return findings

    def detect_segmentation_violations(self, flows: Iterable[FlowRecord]) -> list[NetworkFinding]:
        """Flag East-West zone flows that violate configured micro-segmentation rules."""
        if not self.segmentation_rules:
            return []

        allowed_by_pair: dict[tuple[str, str], set[int]] = defaultdict(set)
        for rule in self.segmentation_rules:
            allowed_by_pair[(rule.src_zone, rule.dst_zone)].update(rule.allowed_ports)

        findings: list[NetworkFinding] = []
        for flow in flows:
            if flow.src_zone == flow.dst_zone:
                continue
            allowed_ports = allowed_by_pair.get((flow.src_zone, flow.dst_zone))
            if allowed_ports is None or (allowed_ports and flow.dst_port not in allowed_ports):
                findings.append(
                    NetworkFinding(
                        tenant_id=flow.tenant_id,
                        finding_type="microsegmentation_violation",
                        severity="high",
                        confidence=0.92,
                        src_ip=flow.src_ip,
                        target=f"{flow.dst_ip}:{flow.dst_port}",
                        mitre_technique="T1021",
                        summary=(
                            f"Unauthorized East-West flow from {flow.src_zone} ({flow.src_ip}) "
                            f"to {flow.dst_zone} ({flow.dst_ip}:{flow.dst_port})"
                        ),
                        evidence={
                            "src_zone": flow.src_zone,
                            "dst_zone": flow.dst_zone,
                            "dst_port": flow.dst_port,
                            "protocol": flow.protocol,
                        },
                    )
                )
        return findings
