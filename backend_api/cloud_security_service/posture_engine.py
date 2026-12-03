"""Enterprise Cloud & Kubernetes Security Posture Management (CSPM) engine."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class CloudResourceSpec:
    """Normalized cloud/Kubernetes resource configuration for posture evaluation."""

    provider: str  # aws | gcp | azure | kubernetes
    resource_type: str  # s3_bucket | iam_policy | ec2_instance | rds_instance | k8s_pod
    resource_id: str
    public_access: bool = False
    encrypted: bool = True
    imdsv2_required: bool = True
    wildcard_admin: bool = False
    privileged_container: bool = False


@dataclass(frozen=True)
class CloudPostureFinding:
    """Actionable CSPM finding with remediation."""

    provider: str
    resource_type: str
    resource_id: str
    severity: str
    control_id: str
    title: str
    remediation: str


@dataclass(frozen=True)
class CloudPostureReport:
    """Aggregated tenant cloud posture score and findings."""

    score: int
    grade: str
    total_resources: int
    findings: tuple[CloudPostureFinding, ...]


class CloudPostureEngine:
    """Evaluates cloud & Kubernetes resource configurations against security controls."""

    def evaluate(self, resources: Sequence[CloudResourceSpec]) -> CloudPostureReport:
        findings: list[CloudPostureFinding] = []
        penalty = 0

        for res in resources:
            if res.public_access:
                findings.append(
                    CloudPostureFinding(
                        provider=res.provider,
                        resource_type=res.resource_type,
                        resource_id=res.resource_id,
                        severity="critical",
                        control_id="CSPM-PUBLIC-01",
                        title="Resource allows public internet exposure",
                        remediation="Enable public-access block and restrict ingress via private VPC/SG.",
                    )
                )
                penalty += 25

            if not res.encrypted:
                findings.append(
                    CloudPostureFinding(
                        provider=res.provider,
                        resource_type=res.resource_type,
                        resource_id=res.resource_id,
                        severity="high",
                        control_id="CSPM-CRYPTO-02",
                        title="Encryption at rest is disabled",
                        remediation="Enable KMS/CMK encryption at rest on storage or database resource.",
                    )
                )
                penalty += 15

            if res.resource_type == "ec2_instance" and not res.imdsv2_required:
                findings.append(
                    CloudPostureFinding(
                        provider=res.provider,
                        resource_type=res.resource_type,
                        resource_id=res.resource_id,
                        severity="high",
                        control_id="CSPM-IMDS-03",
                        title="Instance permits IMDSv1 metadata access",
                        remediation="Set HttpTokens=required to enforce IMDSv2 against SSRF.",
                    )
                )
                penalty += 15

            if res.wildcard_admin:
                findings.append(
                    CloudPostureFinding(
                        provider=res.provider,
                        resource_type=res.resource_type,
                        resource_id=res.resource_id,
                        severity="critical",
                        control_id="CSPM-IAM-04",
                        title="IAM policy grants wildcard administrative privileges (*:*)",
                        remediation="Replace wildcard permissions with least-privilege scoped actions.",
                    )
                )
                penalty += 25

            if res.privileged_container:
                findings.append(
                    CloudPostureFinding(
                        provider=res.provider,
                        resource_type=res.resource_type,
                        resource_id=res.resource_id,
                        severity="critical",
                        control_id="CSPM-K8S-05",
                        title="Kubernetes pod runs with privileged securityContext",
                        remediation="Set securityContext.privileged=false and drop NET_RAW/ALL capabilities.",
                    )
                )
                penalty += 20

        score = max(0, 100 - penalty)
        grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
        return CloudPostureReport(
            score=score,
            grade=grade,
            total_resources=len(resources),
            findings=tuple(findings),
        )
