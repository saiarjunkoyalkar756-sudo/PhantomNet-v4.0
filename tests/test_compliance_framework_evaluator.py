"""Tests for enterprise compliance framework evaluator."""
from __future__ import annotations

from backend_api.compliance_service.framework_evaluator import evaluate_compliance_framework


def test_soc2_passes_all_controls_when_hardened():
    report = evaluate_compliance_framework(framework="soc2")
    assert report.score == 100
    assert report.passed_count == report.total_controls


def test_hipaa_flags_insufficient_retention_and_missing_mfa():
    report = evaluate_compliance_framework(
        framework="hipaa",
        mfa_enforced=False,
        siem_retention_days=90,
    )
    assert report.score == 60
    failed = {c.control_id for c in report.controls if c.status == "fail"}
    assert failed == {"HIPAA-AC-01", "HIPAA-LOG-03"}
