# PhantomNet V0.9 — Baseline Audit

- **Branch:** `feat/platform-v0.2-polish`
- **Starting HEAD:** `8ffc0b5573aee5dc1f6b54812bf616d365abd14f` (V0.8)
- **Protected files:** Verified untouched and unstaged (`backend_api/shared/database.py`, `main.py`, `tests/test_studio_phase5.py`, `a7b8c9d0e1f2_add_exploration_graph.py`, `backend_api/exploration_graph_service/`, `docs/PHASE_U_*`, `files.txt`, `m`).
- **Safety posture:** `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false`. All 4 live adapters/transports remain disabled.

## Defects Identified for V0.9
1. **WCAG tab keyboard navigation gap in `UnifiedInvestigationHub.jsx`:** Missing `ArrowRight`/`ArrowLeft`/`Home`/`End` handlers, roving `tabIndex`, `aria-controls`, `role="tabpanel"`, and `aria-labelledby`.
2. **Stale response / unmount race risk in `UnifiedInvestigationHub.jsx`:** `load()` lacked a `mountedRef` + request-sequence guard (`reqSeqRef`).
3. **Unbounded timeline rendering on large offline datasets:** `timeline.map()` rendered all rows directly without memoized filtering or pagination (`25`/page).
4. **Missing screen-reader status announcement:** `Run Offline Analysis` lacked a `role="status" aria-live="polite"` confirmation banner.
5. **Pagination asymmetry on `GET /api/platform/traffic-intelligence/v05/reports`:** Supported `limit` only, unlike V0.6's `limit` + `offset` contract.
