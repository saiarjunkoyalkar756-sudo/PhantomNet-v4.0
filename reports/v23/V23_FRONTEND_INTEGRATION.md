# PhantomNet V2.3 — Frontend Integration

- Added `dashboard_frontend/src/components/platform/OrchestrationMemoryPanel.jsx` and mounted it inside `UnifiedInvestigationHub.jsx` (zero duplicate dashboard pages).
- Surfaces:
  - P1–P4 prioritized investigation queue (`GET /v06/orchestration`) with lifecycle distribution (`open`/`investigating`/`reviewed`/`closed`) and clickable report switching.
  - Historical intelligence memory matches (`GET /v06/reports/{report_id}/memory`) explicitly badged `historical_only` ("never treated as current facts").
- Includes loading, empty, and error states.
