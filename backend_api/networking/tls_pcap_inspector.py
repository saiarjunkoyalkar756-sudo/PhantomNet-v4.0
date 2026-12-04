"""Networking-layer TLS fingerprint (JA3/JA4), weak-cipher, and port-scan detector."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable

KNOWN_MALICIOUS_JA3: dict[str, str] = {
    "e7d705a3286e19ea42f587b344ee6865": "CobaltStrike / Tor-like TLS client",
    "6734f37431670b3ab4292b8f60f29984": "Trickbot / Emotet TLS loader",
    "51c64c77e60f3980eea90869b68c58a8": "Metasploit Meterpreter HTTPS",
    "a0e9f5d64349fb13191bc781f81f42e1": "AsyncRAT / NjRAT TLS beacon",
}
WEAK_TLS_VERSIONS = frozenset({"SSLv3", "TLSv1.0", "TLSv1.1", "TLS1.0", "TLS1.1"})


@dataclass(frozen=True)
class TlsSessionRecord:
    """Normalized TLS handshake metadata (from Zeek/Suricata/eBPF)."""

    tenant_id: str
    src_ip: str
    dst_ip: str
    dst_port: int = 443
    ja3_hash: str = ""
    tls_version: str = "TLSv1.3"
    sni: str = ""
    self_signed: bool = False


@dataclass(frozen=True)
class PortProbeRecord:
    """Normalized connection attempt for horizontal/vertical scan detection."""

    tenant_id: str
    src_ip: str
    dst_ip: str
    dst_port: int


@dataclass(frozen=True)
class NetworkSecurityFinding:
    """Finding emitted by TLS/port-scan inspector."""

    tenant_id: str
    finding_type: str
    severity: str
    src_ip: str
    target: str
    mitre_technique: str
    summary: str


def inspect_tls_sessions(sessions: Iterable[TlsSessionRecord]) -> list[NetworkSecurityFinding]:
    """Detect known C2 JA3 fingerprints, deprecated TLS versions, and untrusted self-signed certs."""
    findings: list[NetworkSecurityFinding] = []
    for sess in sessions:
        ja3 = sess.ja3_hash.strip().lower()
        if ja3 and ja3 in KNOWN_MALICIOUS_JA3:
            findings.append(
                NetworkSecurityFinding(
                    tenant_id=sess.tenant_id,
                    finding_type="malicious_ja3_fingerprint",
                    severity="critical",
                    src_ip=sess.src_ip,
                    target=f"{sess.dst_ip}:{sess.dst_port}",
                    mitre_technique="T1071.001",
                    summary=f"Matched known C2 JA3 {ja3} ({KNOWN_MALICIOUS_JA3[ja3]})",
                )
            )
        if sess.tls_version.strip() in WEAK_TLS_VERSIONS:
            findings.append(
                NetworkSecurityFinding(
                    tenant_id=sess.tenant_id,
                    finding_type="deprecated_tls_version",
                    severity="medium",
                    src_ip=sess.src_ip,
                    target=f"{sess.sni or sess.dst_ip}:{sess.dst_port}",
                    mitre_technique="T1557",
                    summary=f"Deprecated {sess.tls_version} handshake observed",
                )
            )
        if sess.self_signed:
            findings.append(
                NetworkSecurityFinding(
                    tenant_id=sess.tenant_id,
                    finding_type="self_signed_tls_certificate",
                    severity="medium",
                    src_ip=sess.src_ip,
                    target=f"{sess.sni or sess.dst_ip}:{sess.dst_port}",
                    mitre_technique="T1587.003",
                    summary="Outbound TLS connection to untrusted self-signed certificate",
                )
            )
    return findings


def detect_port_scans(
    probes: Iterable[PortProbeRecord],
    *,
    vertical_port_threshold: int = 10,
    horizontal_host_threshold: int = 10,
) -> list[NetworkSecurityFinding]:
    """Detect vertical port scans (many ports on one host) and horizontal sweeps (one port across many hosts)."""
    ports_per_pair: dict[tuple[str, str, str], set[int]] = defaultdict(set)
    hosts_per_port: dict[tuple[str, str, int], set[str]] = defaultdict(set)

    for p in probes:
        ports_per_pair[(p.tenant_id, p.src_ip, p.dst_ip)].add(p.dst_port)
        hosts_per_port[(p.tenant_id, p.src_ip, p.dst_port)].add(p.dst_ip)

    findings: list[NetworkSecurityFinding] = []
    for (tenant_id, src_ip, dst_ip), ports in ports_per_pair.items():
        if len(ports) >= vertical_port_threshold:
            findings.append(
                NetworkSecurityFinding(
                    tenant_id=tenant_id,
                    finding_type="vertical_port_scan",
                    severity="high",
                    src_ip=src_ip,
                    target=dst_ip,
                    mitre_technique="T1046",
                    summary=f"{src_ip} probed {len(ports)} distinct ports on {dst_ip}",
                )
            )

    for (tenant_id, src_ip, dst_port), hosts in hosts_per_port.items():
        if len(hosts) >= horizontal_host_threshold:
            findings.append(
                NetworkSecurityFinding(
                    tenant_id=tenant_id,
                    finding_type="horizontal_network_sweep",
                    severity="high",
                    src_ip=src_ip,
                    target=f"port:{dst_port}",
                    mitre_technique="T1046",
                    summary=f"{src_ip} swept port {dst_port} across {len(hosts)} hosts",
                )
            )
    return findings
