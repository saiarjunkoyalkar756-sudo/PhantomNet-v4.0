# PhantomNet V1.1 — Baseline Audit

- **Branch:** `feat/platform-v0.2-polish`
- **HEAD (pre-V1.1):** `233afa728e6e81aae95640660646afa8536add66` (`feat(ux): add UnifiedIntelligenceBanner and investigation lifecycle nav to OverviewPage`)
- **Protected files:** Confirmed untouched and unstaged (`backend_api/shared/database.py`, `main.py`, `tests/test_studio_phase5.py`, `a7b8c9d0e1f2_add_exploration_graph.py`, `backend_api/exploration_graph_service/`, `docs/PHASE_U_*`, `files.txt`, `m`).
- **Safety posture:** `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false`. All 4 live adapters/transports remain disabled.

## Existing Routes & Components Inspected
- `/overview` → `OverviewPage.jsx` + `UnifiedIntelligenceBanner.jsx`
- `/traffic-intelligence` → `TrafficIntelligencePage.jsx`
- `/investigations` → `InvestigationsWorkspacePage.jsx` + `UnifiedInvestigationHub.jsx`
- `/evidence` → `EvidenceExplorerPage.jsx`
- `/defence-readiness` → `DefenceReadinessPage.jsx` + `V06DecisionQualityPanel.jsx` + `V05InvestigationPanel.jsx`

## Existing Utilities
- `src/utils/authRedirect.js`
- `src/utils/workflowValidation.js`
- No shared URL investigation-context helper existed yet — creating `src/utils/investigationContext.js`.

## Canonical Identifiers & APIs Reused (Zero New Routes or Migrations)
- `investigation_id`, `report_id`, `evidence_id`, `source`
- `GET /api/platform/traffic-intelligence/v06/reports` (`limit`, `offset`, tenant-scoped)
- `GET /api/platform/traffic-intelligence/v05/reports` (`limit`, `offset`, tenant-scoped)
