"""Source contract for the governed response and advisory-triage workspace."""
from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT / "dashboard_frontend/src/pages/SOARPage.jsx"
SERVICE = ROOT / "dashboard_frontend/src/services/governedResponse.service.js"


def test_governed_response_workspace_uses_only_supported_control_plane_operations():
    source = WORKSPACE.read_text(encoding="utf-8")
    service = SERVICE.read_text(encoding="utf-8")

    for operation in (
        "fetchContainmentRequests",
        "createContainmentRequest",
        "fetchContainmentPreflight",
        "decideContainmentRequest",
        "executeContainmentRequest",
        "rollbackContainmentRequest",
        "verifyContainmentAudit",
        "fetchDefensePolicies",
        "evaluateDefenseDetection",
    ):
        assert operation in source
        assert operation in service

    assert "VITE_SOAR_API_URL" in service
    assert "/governed-containment" in service
    assert "AutoResponseControlPanel" in source
    assert "AuditChainPanel" in source


def test_governed_response_workspace_does_not_restore_fixture_or_autonomous_controls():
    source = WORKSPACE.read_text(encoding="utf-8")

    for unsafe_component in (
        "FALLBACK_PLAYBOOKS",
        "pendingApprovals",
        "activeExecutions",
        "recentRuns",
        "blockedIps",
        "handleTriggerPlaybook",
        "DEPLOY MITIGATION",
        "AUTHORIZE",
        "UNBAN",
        "EXECUTE REMOTE PATCH",
        "Blockchain Ledgers",
        "LAUNCH DYNAMIC ACQUISITION",
        "Automatic containment enabled",
        "Execute without approval",
    ):
        assert unsafe_component not in source

    assert "fetchAutoResponsePolicy" in source
    assert "triggerAutoResponseKillSwitch" in source
    assert "ConfirmActionDialog" in source
