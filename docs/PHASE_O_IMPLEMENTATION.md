# Phase O — Closure of Release-Candidate Audit Findings N-1 through N-6

> **Branch:** `feat/platform-v0.2-polish` (base `ffd7ea2`, zero database migrations, no push/tags/release/deploy).

## Summary of Closures

| Finding | Root Cause | Files Changed | Resolution |
|---|---|---|---|
| **O1 (N-1)** | `ProviderFailoverPool` had zero runtime callers. | `backend_api/runtime/planner.py` | Added optional `provider_pool` support to `AutonomousPlanner`, recording `provider_used`, `profile_used`, `fallback_used`, `fallback_reason`, and `attempt_count` in `planner.plan_created` events with zero secret exposure. Preserves single-`LlmProviderClient` compatibility. |
| **O2 (N-2)** | `enforce_execution_budget` ran only in `DagWorkflowExecutor`, not in `AutonomousEngine.run_task`. | `backend_api/runtime/engine.py` | Wired `enforce_execution_budget` into every iteration of `AutonomousEngine.run_task` (duration, turns, task tokens, tenant tokens). Exhaustion records `checkpoint["budget_status"]`, emits `task.budget_exhausted`, increments `phantomnet_tasks_total{status="budget_exhausted"}`, and transitions cleanly to `failed`. |
| **O3 (N-3)** | `deploy/community/docker-compose.yml` had no worker service profile. | `deploy/community/docker-compose.yml` | Added optional `profiles: ["worker"]` service running `python -m backend_api.runtime.durable_worker`, depending only on `postgres` and `migrate` (zero mandatory Redis, Kafka, or Neo4j). |
| **O4 (N-4)** | Phase J memory lifecycle APIs had no UI controls. | `dashboard_frontend/src/services/platform.service.js`, `dashboard_frontend/src/pages/KnowledgeMemoryPage.jsx` | Added `deduplicateMemoryApi`, `compactMemoryApi`, `cleanupMemoryApi`, plus duplicate scan, 90d TTL preview, and confirmed purge controls (preserving pinned records). |
| **O5 (N-5)** | `fetchTaskTimelineApi` was exported but unused. | `dashboard_frontend/src/pages/TaskDetailPage.jsx` | Wired `fetchTaskTimelineApi` into `Events & Logs` tab with a chronological **Trace Timeline** section showing `trace_id`, actor, action, message, and timestamp, with graceful unavailable handling. |
| **O6 (N-6)** | New env vars were missing from `.env.example` and `README.md`. | `deploy/community/.env.example`, `README.md` | Documented `PHANTOMNET_REQUIRE_REDIS`, `PHANTOMNET_ENABLE_KAFKA`, `PHANTOMNET_ENABLE_NEO4J`, `PHANTOMNET_MAX_*` budgets, and `--profile worker` settings. |

## Remaining Limitations
- Runtime metrics and circuit-breaker state remain **in-process** per Python worker/API process.
- Built-in DAG node handlers and defence scenarios remain deterministic and simulation-only.
- Pre-existing untracked `backend_api/exploration_graph_service/` and `a7b8c9d0e1f2_add_exploration_graph.py` remain excluded and untouched.
- Default `AutonomousPlanner()` uses `LlmProviderClient` unless a `ProviderFailoverPool` is explicitly passed or configured.
