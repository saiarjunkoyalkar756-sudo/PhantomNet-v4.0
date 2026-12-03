"""Deterministic IOC classification and risk assessment engine."""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass

from backend_api.networking.telemetry_analyzer import shannon_entropy

SHA256_RE = re.compile(r"^[a-fA-F0-9]{64}$")
DOMAIN_RE = re.compile(r"^(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}$")
SUSPICIOUS_TLDS = frozenset({"top", "xyz", "click", "tk", "pw", "zip", "mov"})


@dataclass(frozen=True)
class IocAssessment:
    """Structured IOC classification and advisory assessment."""

    indicator: str
    ioc_type: str  # ipv4 | ipv6 | domain | sha256 | unknown
    classification: str  # internal_reserved | suspicious | informational | invalid
    risk_level: str  # high | medium | low | info
    signals: tuple[str, ...]
    advisory_summary: str


def assess_ioc(indicator: str) -> IocAssessment:
    """Classify an IP, domain, or SHA-256 hash without fabricating external provider hits."""
    raw = indicator.strip()
    if SHA256_RE.match(raw):
        return IocAssessment(
            indicator=raw.lower(),
            ioc_type="sha256",
            classification="informational",
            risk_level="info",
            signals=("valid_sha256_digest",),
            advisory_summary="Valid SHA-256 file digest normalized for cross-feed correlation.",
        )

    try:
        ip_obj = ipaddress.ip_address(raw)
        ioc_type = "ipv4" if ip_obj.version == 4 else "ipv6"
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
            return IocAssessment(
                indicator=str(ip_obj),
                ioc_type=ioc_type,
                classification="internal_reserved",
                risk_level="low",
                signals=("rfc1918_or_reserved_address",),
                advisory_summary="Internal/reserved IP address; not routable on public internet.",
            )
        return IocAssessment(
            indicator=str(ip_obj),
            ioc_type=ioc_type,
            classification="informational",
            risk_level="info",
            signals=("public_routable_ip",),
            advisory_summary="Publicly routable IP address; correlate with gateway/SIEM telemetry.",
        )
    except ValueError:
        pass

    if DOMAIN_RE.match(raw):
        lowered = raw.lower()
        labels = lowered.split(".")
        tld = labels[-1]
        entropy = shannon_entropy(".".join(labels[:-1]))
        signals: list[str] = []
        if tld in SUSPICIOUS_TLDS:
            signals.append(f"high_risk_tld:{tld}")
        if entropy >= 3.6:
            signals.append(f"high_label_entropy:{entropy:.2f}")
        if signals:
            return IocAssessment(
                indicator=lowered,
                ioc_type="domain",
                classification="suspicious",
                risk_level="high" if len(signals) >= 2 else "medium",
                signals=tuple(signals),
                advisory_summary="Domain exhibits elevated lexical risk indicators.",
            )
        return IocAssessment(
            indicator=lowered,
            ioc_type="domain",
            classification="informational",
            risk_level="info",
            signals=("valid_fqdn",),
            advisory_summary="Valid domain indicator ready for DNS/proxy log correlation.",
        )

    return IocAssessment(
        indicator=raw,
        ioc_type="unknown",
        classification="invalid",
        risk_level="info",
        signals=("unrecognized_indicator_format",),
        advisory_summary="Indicator did not match IPv4, IPv6, FQDN, or SHA-256.",
    )
