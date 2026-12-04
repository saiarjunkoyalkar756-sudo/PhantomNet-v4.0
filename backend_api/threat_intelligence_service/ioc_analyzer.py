"""Deterministic IOC classification and risk assessment engine."""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Lock
from typing import Any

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


_STIX_PATTERN_RE = re.compile(
    r"\[(?:ipv4-addr|ipv6-addr|domain-name|url):value\s*=\s*'([^']+)'|"
    r"file:hashes\.'SHA-256'\s*=\s*'([a-fA-F0-9]{64})'",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ThreatFeedIndicator:
    """Normalized IOC ingested from MISP, STIX 2.1, or TAXII 2.1 feeds."""

    tenant_id: str
    indicator: str
    ioc_type: str
    source: str  # misp | stix2 | taxii2
    confidence: int = 80
    tags: tuple[str, ...] = field(default_factory=tuple)
    mitre_technique: str = "T1071"
    ingested_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


def parse_misp_event_attributes(tenant_id: str, payload: dict[str, Any]) -> list[ThreatFeedIndicator]:
    """Extract normalized indicators from MISP Event JSON."""
    events: list[dict[str, Any]] = []
    if isinstance(payload.get("Event"), dict):
        events.append(payload["Event"])
    elif isinstance(payload.get("response"), list):
        for item in payload["response"]:
            if isinstance(item, dict) and isinstance(item.get("Event"), dict):
                events.append(item["Event"])
    elif isinstance(payload.get("Attribute"), list):
        events.append(payload)

    type_map = {
        "ip-src": "ipv4",
        "ip-dst": "ipv4",
        "domain": "domain",
        "hostname": "domain",
        "sha256": "sha256",
        "ja3-fingerprint-md5": "ja3",
        "url": "url",
    }
    results: list[ThreatFeedIndicator] = []
    for ev in events:
        ev_tags = tuple(str(t.get("name", "")) for t in (ev.get("Tag") or []) if isinstance(t, dict) and t.get("name"))
        for attr in ev.get("Attribute") or []:
            if not isinstance(attr, dict):
                continue
            raw_type = str(attr.get("type", "")).lower()
            val = str(attr.get("value", "")).strip()
            if not val or raw_type not in type_map:
                continue
            results.append(
                ThreatFeedIndicator(
                    tenant_id=tenant_id,
                    indicator=val.lower() if type_map[raw_type] in {"domain", "sha256", "ja3"} else val,
                    ioc_type=type_map[raw_type],
                    source="misp",
                    confidence=int(attr.get("confidence", 85) or 85),
                    tags=ev_tags,
                    mitre_technique=str(attr.get("mitre_technique", "T1071")),
                )
            )
    return results


def parse_stix2_bundle(tenant_id: str, bundle: dict[str, Any], source: str = "stix2") -> list[ThreatFeedIndicator]:
    """Extract normalized indicators from a STIX 2.1 / TAXII 2.1 JSON bundle."""
    objects = bundle.get("objects") or []
    results: list[ThreatFeedIndicator] = []
    for obj in objects:
        if not isinstance(obj, dict) or obj.get("type") != "indicator":
            continue
        pattern = str(obj.get("pattern", ""))
        labels = tuple(str(x) for x in (obj.get("labels") or []))
        confidence = int(obj.get("confidence", 80) or 80)
        for match in _STIX_PATTERN_RE.finditer(pattern):
            val = (match.group(1) or match.group(2) or "").strip()
            if not val:
                continue
            if match.group(2):
                ioc_type = "sha256"
                norm_val = val.lower()
            elif "domain-name" in match.group(0).lower():
                ioc_type = "domain"
                norm_val = val.lower()
            elif "url" in match.group(0).lower():
                ioc_type = "url"
                norm_val = val
            else:
                ioc_type = "ipv4" if ":" not in val else "ipv6"
                norm_val = val
            results.append(
                ThreatFeedIndicator(
                    tenant_id=tenant_id,
                    indicator=norm_val,
                    ioc_type=ioc_type,
                    source=source,
                    confidence=confidence,
                    tags=labels,
                )
            )
    return results


class ThreatIntelStore:
    """Thread-safe tenant-scoped threat intelligence indicator store."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._indicators: dict[str, dict[str, ThreatFeedIndicator]] = {}

    def ingest(self, tenant_id: str, items: list[ThreatFeedIndicator]) -> int:
        with self._lock:
            bucket = self._indicators.setdefault(tenant_id, {})
            for item in items:
                bucket[item.indicator] = item
            return len(items)

    def list_indicators(self, tenant_id: str, source: str | None = None) -> list[ThreatFeedIndicator]:
        with self._lock:
            vals = list(self._indicators.get(tenant_id, {}).values())
        if source:
            vals = [v for v in vals if v.source == source]
        return vals

    def lookup(self, tenant_id: str, indicator: str) -> ThreatFeedIndicator | None:
        key = indicator.strip()
        with self._lock:
            bucket = self._indicators.get(tenant_id, {})
            return bucket.get(key) or bucket.get(key.lower())

    def match_candidates(self, tenant_id: str, candidates: list[str | None]) -> list[ThreatFeedIndicator]:
        hits: list[ThreatFeedIndicator] = []
        seen: set[str] = set()
        for cand in candidates:
            if not cand:
                continue
            hit = self.lookup(tenant_id, str(cand))
            if hit and hit.indicator not in seen:
                seen.add(hit.indicator)
                hits.append(hit)
        return hits
