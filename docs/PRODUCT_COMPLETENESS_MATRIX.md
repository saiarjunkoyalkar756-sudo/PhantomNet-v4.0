# PhantomNet — Product Completeness Matrix

> Verified against `feat/platform-v0.2-polish` at **`1ad9342`**.
> Legend: `complete` = end-to-end backend + UI + automated tests; `partial` = working with documented limitations; `excluded` = intentionally simulation-only or out of scope.

| # | Feature | Frontend | Backend Route / Service | Persistence | Status | Remaining Limitation |
|---|---|---|---|---|---|---|
| 1 | Auth & account lifecycle | `Login.jsx`, `RegisterPage.jsx` | `/api/auth/*` (`iam_service`) | `users`, `session_tokens` | **complete** | — |
| 2 | Tenant/workspace isolation | Auth store / headers | All `/api/platform/*` | `tenant_id` scoped | **complete** | — |
| 3 | Agent creation & editing | `AgentManagementPage.jsx` | `/api/platform/agents` | `agent_definitions`, versions | **complete** | — |
| 4 | Agent role & instructions | `AgentManagementPage.jsx` | `studio_routes.py` | version snapshots | **complete** | — |
| 5 | Model provider config | `ModelProvidersPage.jsx` | `llm_client.py`, `provider_pool.py` | env / runtime | **partial** | Failover pool wired into `AutonomousPlanner`; UI multi-profile form deferred |
| 6 | Task creation & submission | `NewTaskPage.jsx` | `POST /api/platform/tasks` | `task_sessions` | **complete** | — |
| 7 | Task execution & worker | `TasksSessionsPage.jsx` | `AutonomousEngine`, `durable_worker.py` | `task_sessions`, `worker_leases` | **complete** | Multi-node HA not tested |
| 8 | Pause / resume / cancel | `TaskDetailPage.jsx` | `/tasks/:id/{pause,resume,cancel,retry}` | `task_sessions` | **complete** | — |
| 9 | Task detail & timeline | `TaskDetailPage.jsx` | `GET /api/platform/tasks/:id/timeline` | `execution_events` | **complete** | — |
| 10 | DAG workflow builder | `WorkflowBuilderPage.jsx` | `/workflows/graph` | `graph_nodes`, `graph_edges` | **complete** | Live node SSE coloring deferred |
| 11 | DAG validate & execute | `WorkflowBuilderPage.jsx` | `/workflows/{validate,execute}` | `checkpoint["dag"]` | **complete** | Deterministic safe node handlers |
| 12 | Workflow run inspection | `TaskDetailPage.jsx` | `/tasks/:id` | `task_sessions` | **complete** | — |
| 13 | Agent sessions | `AIWorkspacePage.jsx` | `/agent-sessions` | `agent_sessions` | **complete** | — |
| 14 | Memory & knowledge | `KnowledgeMemoryPage.jsx` | `/memory`, `/memory/search` | `memory_records` | **complete** | Keyword+recency+confidence+provenance (not vector DB) |
| 15 | Memory lifecycle ops | `KnowledgeMemoryPage.jsx` | `/memory/{deduplicate,compact,cleanup}` | `memory_records` | **complete** | Compaction UI trigger available via API |
| 16 | Exploration graph | `ExplorationGraphPage.jsx` | `/graphs/dual` | `graph_nodes`, `graph_edges` | **partial** | Untracked `exploration_graph_service` kept separate |
| 17 | Findings & evidence | `EvidenceExplorerPage.jsx` | `evidence_explorer/service.py` | derived projections | **complete** | — |
| 18 | Governance & approvals | `DecisionsPage.jsx` | `governance/store.py` | `graph_nodes` (`governance`) | **complete** | — |
| 19 | Synthetic defence scenarios | `DefenceReadinessPage.jsx` | `/governance/scenarios/*` | `graph_nodes` (`scenario`) | **complete** | Strictly `is_synthetic=true`, `is_simulated=true` |
| 20 | Health & readiness | `OverviewPage.jsx` | `/health`, `/ready`, `/metrics` | live probes | **complete** | Metrics are process-local |
| 21 | Usage & budgets | `OverviewPage.jsx`, `TaskDetailPage.jsx` | `/budgets/summary`, `usage_service.py` | `provider_usage` | **complete** | — |
| 22 | Activity & audit logs | `ActivityLogsPage.jsx` | `/platform/events` | `execution_events` (append-only) | **complete** | — |
| 23 | Settings & env config | `ConfigurationSettingsPage.jsx` | `deploy/community/.env.example` | env | **complete** | — |
| 24 | Live cyber enforcement | — | — | — | **excluded** | Intentionally prohibited in simulation-only scope |
