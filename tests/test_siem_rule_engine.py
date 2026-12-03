"""Tests for enterprise SIEM multi-format normalizer and Sigma-style rule engine."""
from __future__ import annotations

from backend_api.siem_ingest_service.rule_engine import (
    SiemRuleEngine,
    normalize_log_record,
)


def test_normalizes_and_detects_cloudtrail_k8s_and_syslog_events():
    cloudtrail_event = normalize_log_record(
        tenant_id="tenant-1",
        raw={
            "eventSource": "iam.amazonaws.com",
            "eventName": "AttachUserPolicy",
            "sourceIPAddress": "203.0.113.10",
            "userIdentity": {"userName": "deploy-bot"},
        },
    )
    k8s_event = normalize_log_record(
        tenant_id="tenant-1",
        raw={
            "kind": "Event",
            "auditID": "audit-123",
            "verb": "get",
            "requestURI": "/api/v1/secrets",
            "sourceIPs": ["198.51.100.77"],
            "user": {"username": "system:anonymous"},
        },
    )
    syslog_event = normalize_log_record(
        tenant_id="tenant-1",
        raw="<38>web-01 sshd[1234]: Failed password for invalid user admin from 192.0.2.50 port 22",
    )

    engine = SiemRuleEngine()
    detections = engine.evaluate([cloudtrail_event, k8s_event, syslog_event])
    rule_ids = {d.rule_id for d in detections}

    assert rule_ids == {
        "sigma-aws-iam-priv-esc",
        "sigma-k8s-anonymous-cluster-access",
        "sigma-auth-failed-login",
    }


def test_normalizes_cef_log_extracting_ip_and_severity():
    cef = normalize_log_record(
        tenant_id="tenant-2",
        raw="CEF:0|PhantomNet|WAF|4.0|SQLI_BLOCK|SQL Injection Blocked|9|src=198.51.100.99 dst=10.0.0.5",
    )

    assert cef.source_format == "cef"
    assert cef.severity == "high"
    assert cef.src_ip == "198.51.100.99"
