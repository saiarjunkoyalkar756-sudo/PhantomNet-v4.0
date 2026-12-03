"""Enterprise Compliance Framework Evaluator (SOC2, ISO-27001, HIPAA, PCI-DSS)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ComplianceControlResult:
    """Single compliance control evaluation."""

    control_id: str
    title: str
    status: str  # pass | fail
    remediation: str


@dataclass(frozen=True)
class ComplianceEvaluationReport:
    """Aggregated compliance readiness report for a framework."""

    framework: str
    score: int
    passed_count: int
    total_controls: int
    controls: tuple[ComplianceControlResult, ...]


def evaluate_compliance_framework(
    *,
    framework: str,
    mfa_enforced: bool = True,
    hmac_audit_enabled: bool = True,
    siem_retention_days: int = 90,
    encryption_at_rest: bool = True,
    tenant_isolation_verified: bool = True,
) -> ComplianceEvaluationReport:
    """Evaluate tenant controls against SOC2, ISO-27001, HIPAA, or PCI-DSS."""
    fw = framework.strip().lower()
    min_retention = 365 if fw in {"hipaa", "pci_dss"} else 90

    checks = [
        ComplianceControlResult(
            control_id=f"{fw.upper()}-AC-01",
            title="Multi-Factor Authentication & RBAC Enforcement",
            status="pass" if mfa_enforced else "fail",
            remediation="Enforce TOTP MFA and capability-based RBAC on all operator accounts.",
        ),
        ComplianceControlResult(
            control_id=f"{fw.upper()}-AU-02",
            title="Tamper-Evident HMAC Audit Chain",
            status="pass" if hmac_audit_enabled else "fail",
            remediation="Configure PHANTOMNET_CONTAINMENT_AUDIT_HMAC_KEY for signed audit chains.",
        ),
        ComplianceControlResult(
            control_id=f"{fw.upper()}-LOG-03",
            title=f"SIEM Log Retention (>= {min_retention} days)",
            status="pass" if siem_retention_days >= min_retention else "fail",
            remediation=f"Increase SIEM log retention to at least {min_retention} days.",
        ),
        ComplianceControlResult(
            control_id=f"{fw.upper()}-CR-04",
            title="Encryption at Rest & Transport TLS",
            status="pass" if encryption_at_rest else "fail",
            remediation="Enable KMS/CMK encryption at rest for PostgreSQL and object storage.",
        ),
        ComplianceControlResult(
            control_id=f"{fw.upper()}-TI-05",
            title="Strict Multi-Tenant Data Isolation",
            status="pass" if tenant_isolation_verified else "fail",
            remediation="Scope all database queries and caches by verified tenant_id.",
        ),
    ]

    passed = sum(1 for c in checks if c.status == "pass")
    score = round((passed / len(checks)) * 100)
    return ComplianceEvaluationReport(
        framework=fw,
        score=score,
        passed_count=passed,
        total_controls=len(checks),
        controls=tuple(checks),
    )
