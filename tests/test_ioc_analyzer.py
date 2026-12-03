"""Tests for deterministic IOC analyzer."""
from __future__ import annotations

from backend_api.threat_intelligence_service.ioc_analyzer import assess_ioc


def test_assess_ioc_classifies_private_ip_sha256_and_suspicious_domain():
    priv = assess_ioc("10.0.0.5")
    assert priv.ioc_type == "ipv4"
    assert priv.classification == "internal_reserved"

    digest = assess_ioc("a" * 64)
    assert digest.ioc_type == "sha256"

    dom = assess_ioc("a8f9c2d4e1b7093f8a7c6d5e4f3a2b1c.xyz")
    assert dom.ioc_type == "domain"
    assert dom.classification == "suspicious"
    assert dom.risk_level == "high"
