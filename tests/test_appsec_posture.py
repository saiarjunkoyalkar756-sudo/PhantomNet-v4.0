"""Tests for backend AppSec posture and payload risk engine."""
from __future__ import annotations

import base64
import json

from backend_api.security.appsec_posture import ApiEndpointSpec, AppSecPostureEngine


def test_audit_endpoints_flags_unauthenticated_and_unscoped_routes():
    engine = AppSecPostureEngine()
    report = engine.audit_endpoints(
        [
            ApiEndpointSpec(method="GET", path="/health", requires_auth=False, tenant_scoped=False),
            ApiEndpointSpec(method="GET", path="/api/cases", requires_auth=True, tenant_scoped=True),
            ApiEndpointSpec(
                method="POST",
                path="/api/internal/export",
                requires_auth=False,
                tenant_scoped=False,
                rate_limited=False,
                documented=False,
            ),
        ]
    )

    categories = {finding.category for finding in report.findings}
    assert "broken_authentication" in categories
    assert "missing_rate_limit" in categories
    assert "shadow_api" in categories
    assert report.score < 70
    assert report.grade in {"C", "D", "F"}


def test_inspect_payload_catches_ssrf_secret_leak_and_jwt_alg_none():
    engine = AppSecPostureEngine()
    none_header = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).decode().rstrip("=")
    fake_jwt = f"{none_header}.e30."

    findings = engine.inspect_payload(
        target="POST /api/webhooks/test",
        payload='{"url": "http://169.254.169.254/latest/meta-data/", "token": "AKIAIOSFODNN7EXAMPLE"}',
        headers={"Authorization": f"Bearer {fake_jwt}"},
    )

    categories = {finding.category for finding in findings}
    assert {"ssrf_risk", "secret_exposure", "jwt_alg_none"}.issubset(categories)
