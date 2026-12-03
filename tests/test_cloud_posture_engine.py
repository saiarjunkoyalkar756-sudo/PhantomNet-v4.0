"""Tests for enterprise Cloud & Kubernetes Security Posture engine."""
from __future__ import annotations

from backend_api.cloud_security_service.posture_engine import CloudPostureEngine, CloudResourceSpec


def test_cloud_posture_flags_public_bucket_imdsv1_wildcard_iam_and_privileged_pod():
    engine = CloudPostureEngine()
    report = engine.evaluate(
        [
            CloudResourceSpec(provider="aws", resource_type="s3_bucket", resource_id="prod-logs", public_access=True, encrypted=False),
            CloudResourceSpec(provider="aws", resource_type="ec2_instance", resource_id="i-0abc123", imdsv2_required=False),
            CloudResourceSpec(provider="aws", resource_type="iam_policy", resource_id="admin-wildcard", wildcard_admin=True),
            CloudResourceSpec(provider="kubernetes", resource_type="k8s_pod", resource_id="kube-system/debug", privileged_container=True),
        ]
    )

    controls = {f.control_id for f in report.findings}
    assert controls == {"CSPM-PUBLIC-01", "CSPM-CRYPTO-02", "CSPM-IMDS-03", "CSPM-IAM-04", "CSPM-K8S-05"}
    assert report.score == 0
    assert report.grade == "F"


def test_cloud_posture_scores_hardened_resources_as_grade_a():
    engine = CloudPostureEngine()
    report = engine.evaluate(
        [
            CloudResourceSpec(provider="aws", resource_type="s3_bucket", resource_id="secure-vault"),
            CloudResourceSpec(provider="kubernetes", resource_type="k8s_pod", resource_id="app/api"),
        ]
    )

    assert report.score == 100
    assert report.grade == "A"
    assert report.findings == ()
