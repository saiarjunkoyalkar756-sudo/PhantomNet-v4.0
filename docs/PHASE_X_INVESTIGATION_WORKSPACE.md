# PhantomNet Phase X — Autonomous Investigation Workspace

## Status
**LOCAL ACCEPTANCE PASS** (simulation-only, evidence-first, zero new migrations).

## Summary
Phase X connects structured investigations to PhantomNet's existing `GraphNodeRow` (`graph_scope="investigation"`) and append-only `ExecutionEventRepository` without adding database migrations.

### Implemented Components
- **Backend service:** `backend_api/runtime/investigation.py`
  - Explicit separation between `verified_facts` and `ai_hypotheses`.
  - Confidence bounds validation (`0.0 <= confidence <= 1.0`), uncertainty notes, provenance, and `evidence_ids` references.
  - Enforced lifecycle transitions: `open`, `in_review`, `awaiting_approval`, `closed`, `archived` (final).
  - Real audit timeline aggregated from append-only `ExecutionEventRow` entries matching `investigation_id` or `trace_id`.
  - Strict tenant isolation and `scrub_trace_payload` redaction.
- **API routes (`backend_api/gateway_service/platform_routes.py`):**
  - `GET /api/platform/investigations` (`alerts:read`)
  - `POST /api/platform/investigations` (`cases:write`)
  - `GET /api/platform/investigations/{investigation_id}` (`alerts:read`)
  - `POST /api/platform/investigations/{investigation_id}/entries` (`cases:write`)
  - `POST /api/platform/investigations/{investigation_id}/status` (`cases:write`)
- **Frontend UI:** `dashboard_frontend/src/pages/InvestigationsWorkspacePage.jsx` at route `/investigations` (linked under `Agents & Graphs` in `Sidebar.jsx`).

### Verification
- Backend: `tests/test_phase_x_investigations.py` + `tests/test_phase_w_multi_agent.py` → **5 passed, 0 failed** (`3.12s`, exit `0`).
- Frontend: `npm run lint`, Vitest (`InvestigationsWorkspacePage.test.jsx`, `MultiAgentWorkspacePage.test.jsx`), and `npm run build` verified in `task-2618`.

### Safety Boundaries
- All investigations default to `is_synthetic = true`, `simulation_only = true`, `enforcement_executed = false`.
- No live enforcement, push, tag, release, or deployment performed.
