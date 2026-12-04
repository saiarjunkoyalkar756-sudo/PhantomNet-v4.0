"""Tests for TLS JA3/weak-TLS and port-scan network inspector."""
from __future__ import annotations

from backend_api.networking.tls_pcap_inspector import (
    PortProbeRecord,
    TlsSessionRecord,
    detect_port_scans,
    inspect_tls_sessions,
)


def test_inspect_tls_sessions_flags_c2_ja3_weak_tls_and_self_signed():
    findings = inspect_tls_sessions(
        [
            TlsSessionRecord(
                tenant_id="t1",
                src_ip="10.0.1.5",
                dst_ip="198.51.100.77",
                ja3_hash="e7d705a3286e19ea42f587b344ee6865",
                tls_version="TLSv1.0",
                self_signed=True,
            )
        ]
    )
    types = {f.finding_type for f in findings}
    assert types == {
        "malicious_ja3_fingerprint",
        "deprecated_tls_version",
        "self_signed_tls_certificate",
    }


def test_detect_port_scans_flags_vertical_and_horizontal_sweeps():
    vertical = [PortProbeRecord(tenant_id="t1", src_ip="10.0.2.1", dst_ip="10.0.3.5", dst_port=p) for p in range(20, 32)]
    horizontal = [PortProbeRecord(tenant_id="t1", src_ip="10.0.2.2", dst_ip=f"10.0.4.{i}", dst_port=22) for i in range(1, 13)]

    findings = detect_port_scans(vertical + horizontal)
    types = {f.finding_type for f in findings}
    assert types == {"vertical_port_scan", "horizontal_network_sweep"}
