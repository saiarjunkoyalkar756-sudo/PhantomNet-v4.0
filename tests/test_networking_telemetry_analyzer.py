"""Tests for enterprise networking-layer telemetry analyzer."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from backend_api.networking.telemetry_analyzer import (
    DnsQueryRecord,
    FlowRecord,
    NetworkTelemetryAnalyzer,
    SegmentationRule,
)


def test_detects_periodic_c2_beaconing_but_ignores_jittered_traffic():
    base = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
    beacon_flows = [
        FlowRecord(
            tenant_id="tenant-a",
            src_ip="10.0.1.15",
            dst_ip="198.51.100.42",
            dst_port=443,
            protocol="TCP",
            timestamp=base + timedelta(seconds=idx * 30),
        )
        for idx in range(6)
    ]
    normal_deltas = [0, 3, 45, 47, 190, 210]
    normal_flows = [
        FlowRecord(
            tenant_id="tenant-a",
            src_ip="10.0.1.20",
            dst_ip="93.184.216.34",
            dst_port=443,
            protocol="TCP",
            timestamp=base + timedelta(seconds=delta),
        )
        for delta in normal_deltas
    ]

    analyzer = NetworkTelemetryAnalyzer()
    findings = analyzer.detect_c2_beaconing(beacon_flows + normal_flows)

    assert len(findings) == 1
    assert findings[0].finding_type == "c2_beaconing"
    assert findings[0].src_ip == "10.0.1.15"
    assert findings[0].target == "198.51.100.42:443"
    assert findings[0].mitre_technique == "T1071.001"


def test_detects_dns_tunneling_and_nxdomain_bursts():
    queries = [
        DnsQueryRecord(
            tenant_id="tenant-a",
            src_ip="10.0.2.8",
            query_name="a8f9c2d4e1b7093f8a7c6d5e4f3a2b1c9d0e.exfil.example.com",
            record_type="TXT",
            rcode="NOERROR",
        ),
        *[
            DnsQueryRecord(
                tenant_id="tenant-a",
                src_ip="10.0.2.9",
                query_name=f"host{i}.corp.internal",
                rcode="NXDOMAIN",
            )
            for i in range(6)
        ],
    ]

    analyzer = NetworkTelemetryAnalyzer()
    findings = analyzer.detect_dns_tunneling(queries)
    finding_types = {item.finding_type for item in findings}

    assert "dns_tunneling" in finding_types
    assert "dns_dga_nxdomain_burst" in finding_types


def test_detects_east_west_microsegmentation_violations():
    base = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
    rules = [SegmentationRule(src_zone="app", dst_zone="db", allowed_ports=frozenset({5432}))]
    flows = [
        FlowRecord(
            tenant_id="tenant-a",
            src_ip="10.1.0.5",
            dst_ip="10.2.0.10",
            dst_port=5432,
            protocol="TCP",
            timestamp=base,
            src_zone="app",
            dst_zone="db",
        ),
        FlowRecord(
            tenant_id="tenant-a",
            src_ip="10.1.0.5",
            dst_ip="10.2.0.10",
            dst_port=22,
            protocol="TCP",
            timestamp=base,
            src_zone="app",
            dst_zone="db",
        ),
    ]

    analyzer = NetworkTelemetryAnalyzer(segmentation_rules=rules)
    findings = analyzer.detect_segmentation_violations(flows)

    assert len(findings) == 1
    assert findings[0].finding_type == "microsegmentation_violation"
    assert findings[0].evidence["dst_port"] == 22
