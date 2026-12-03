"""Tests for SBOM & package dependency risk auditor."""
from __future__ import annotations

from backend_api.vulnerability_scanner_service.package_auditor import PackageDependency, audit_dependencies


def test_flags_vulnerable_and_unpinned_packages():
    findings = audit_dependencies(
        [
            PackageDependency(ecosystem="npm", name="axios", version="1.19.0"),
            PackageDependency(ecosystem="pypi", name="requests", version="latest"),
            PackageDependency(ecosystem="npm", name="ws", version="8.23.1"),
        ]
    )

    assert len(findings) == 2
    pkgs = {f.package for f in findings}
    assert pkgs == {"axios", "requests"}
