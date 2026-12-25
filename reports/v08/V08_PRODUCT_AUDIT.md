# PhantomNet V0.8 — Product Audit

## 1. Repository Baseline
- **Branch:** `feat/platform-v0.2-polish`
- **HEAD (pre-V0.8):** `c3a1308d7dc5f391b1011c38829faf6284a1cee5` (V0.7)
- **Protected files:** Untouched (`backend_api/shared/database.py`, `main.py`, `tests/test_studio_phase5.py`, `a7b8c9d0e1f2_add_exploration_graph.py`, `backend_api/exploration_graph_service/`, `docs/PHASE_U_*`, `files.txt`, `m`).
- **Safety posture:** `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false`. All 4 live adapters/transports remain disabled.

## 2. Existing Product Surface Mapped
| Capability | Existing Location | API Contract | Audit Finding |
|---|---|---|---|
| Manual Cases & Verified Facts | `InvestigationsWorkspacePage.jsx` | `fetchInvestigationsApi`, `createInvestigationApi`, `addInvestigationEntryApi` | Isolated from V0.5/V0.6/V0.7 automated engine reports. |
| Evidence Explorer | `EvidenceExplorerPage.jsx` | `fetchEvidenceOverviewApi`, `searchEvidenceApi`, `fetchEvidenceTimelineApi`, `fetchEvidenceGraphApi`, `fetchEvidenceDetailApi` | Good 4-tab layout; detail drawer lacks explicit `evidence_id`, timestamp quality flag, and link back to Investigations. |
| 9-Agent Defence Core | `DefenceCorePanel.jsx` (on `DefenceReadinessPage.jsx`) | `fetchDefenceCoreRunsApi`, `runDefenceCoreApi` | Not reachable directly from `InvestigationsWorkspacePage.jsx`. |
| V0.5 Attack Chain & Graph | `V05InvestigationPanel.jsx` (on `DefenceReadinessPage.jsx`) | `fetchV05ReportsApi`, `runV05InvestigationApi` | Chronological timeline & D3 graph live only under Defence Readiness. |
| V0.6/V0.7 Decision Quality | `V06DecisionQualityPanel.jsx` (on `DefenceReadinessPage.jsx`) | `fetchV06ReportsApi`, `runV06AnalysisApi` | Has historical selector & explainability, but isolated from the Investigation Workspace. |
| SSH Incidents | `SshIncidentsPanel.jsx` (on `DefenceReadinessPage.jsx`) | `ssh_incident_service` routes | Intact and preserved. |

## 3. Product Integration Gaps Addressed in V0.8
1. **Fragmented investigation journey:** Unify persisted V0.6/V0.7 reports, V0.5 timeline/evidence, 9-agent activity, and QA challenges inside `InvestigationsWorkspacePage.jsx` via `UnifiedInvestigationHub.jsx` (no duplicate routes or backend APIs).
2. **Execution vs. conclusion distinction:** Make the 9-agent activity table explicitly distinguish *execution status* (`completed`/`failed`) from *conclusion validity* (disputed/challenged).
3. **Evidence Explorer traceability:** Add explicit `evidence_id`, timestamp validity check, observed/inferred badge, and cross-link to `/investigations` in `EvidenceExplorerPage.jsx`.
4. **No internal JSON dumps or hardcoded success states:** All views render structured UI from real API responses with loading, empty, degraded/disputed, error, and success states.
