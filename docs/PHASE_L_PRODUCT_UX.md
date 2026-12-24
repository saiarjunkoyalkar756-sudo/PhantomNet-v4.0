# Phase L — Product UI & Operator Experience

> **Status:** Wired against live Phase A–K backend APIs (zero mock fallbacks when authenticated; zero database migrations).

## Completed Integrations
- **Workflow Builder (`WorkflowBuilderPage.jsx`)**:
  - Added **Validate DAG** (`POST /api/platform/workflows/validate`) and **Execute DAG** (`POST /api/platform/workflows/execute`).
  - Displays server-side layer count, validation/cycle errors, and a direct link to `/tasks/:id` to inspect the live DAG run.
- **Scenario Workspace (`DefenceReadinessPage.jsx` → Scenarios tab)**:
  - Lists built-in synthetic scenario catalog (`GET /api/platform/governance/scenarios`).
  - Launches scenarios (`POST /api/platform/governance/scenarios/run`).
  - Clearly separates `verified_facts` from `ai_hypothesis`, displays `trace_id`, `provenance_hash`, and `confidence`.
  - Provides human `approve` / `reject` / `cancel` gates (`POST /api/platform/governance/scenarios/:id/review`) and displays simulated verification summaries.
- **Overview Dashboard (`OverviewPage.jsx`)**:
  - Live **Runtime Health & Budgets** card consuming `GET /api/platform/metrics/runtime` and `GET /api/platform/budgets/summary` with graceful unavailable fallback.
- **Task Detail (`TaskDetailPage.jsx`)** *(from I4)*:
  - Displays `trace_id` and `budget_status` (including explicit exhausted state).
- **Knowledge & Memory (`KnowledgeMemoryPage.jsx`)** *(from J)*:
  - Displays `epistemic_kind` and effective decayed confidence alongside provenance and updated timestamp.
- **API Client (`platform.service.js`)**:
  - Added `validateWorkflowDagApi`, `executeWorkflowDagApi`, `fetchRuntimeMetricsApi`, `fetchBudgetSummaryApi`, `fetchTaskTimelineApi`, `fetchGovernanceScenariosApi`, `runGovernanceScenarioApi`, `reviewGovernanceScenarioApi`.

## Honest Remaining Gaps
- Live node-by-node color overlays on the React Flow canvas while a DAG executes are not yet streamed via SSE on `WorkflowBuilderPage` (operators follow progress via the linked `/tasks/:id` Task Detail page).
- Dedicated UI controls for memory compaction/TTL cleanup (`POST /api/platform/memory/compact` and `/cleanup`) are API-ready and can be surfaced in a future polish pass.
- In-process metrics (`GET /metrics` and `/metrics/runtime`) reflect the serving API process.
