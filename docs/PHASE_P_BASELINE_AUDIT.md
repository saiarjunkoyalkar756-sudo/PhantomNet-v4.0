# Phase P — Baseline Audit

- **Date:** 2026-12-24
- **Branch:** `feat/platform-v0.2-polish`
- **Actual HEAD:** `1ad9342` (`feat(platform): close phase N audit findings N-1 through N-6`)
- **Immutable Baseline Tag:** `v0.1.0-alpha.1` → `0a98349` (unchanged)
- **Remotes (untouched, zero pushes):** `phantomnet` (target), `origin` (legacy)
- **Reference Repo (`ARTEX`):** Clean and untouched (`40936f8`)

## 1. Architecture Overview

```mermaid
flowchart LR
  UI["React 19 + Vite Dashboard"] --> API["FastAPI Gateway (:8000)"]
  API --> AUTH["IAM / JWT / RBAC / Tenant Scope"]
  API --> RT["AutonomousEngine & DagWorkflowExecutor"]
  RT --> PL["AutonomousPlanner (ProviderFailoverPool)"]
  RT --> WK["WorkerPool / durable_worker.py"]
  RT --> MEM["Hybrid Memory Service"]
  API --> GOV["Governance & Simulation Scenarios"]
  API --> OBS["Tracing (X-Trace-ID) + /metrics + Budgets"]
  RT --> PG[("PostgreSQL 16 (Primary)")]
  WK --> PG
  MEM --> PG
  GOV --> PG
  API --> RD[("Redis 7 (Rate-limit / Optional)")]
```

## 2. Verification of Phase N Findings (Already Closed in Phase O `1ad9342`)
| Finding | Status at `1ad9342` | Evidence |
|---|---|---|
| **N-1** Provider pool callers | **Closed** | `AutonomousPlanner` accepts `provider_pool` & records `provider_used` / `fallback_used` / `fallback_reason` (`test_phase_o_integration.py` PASSED) |
| **N-2** Engine budget enforcement | **Closed** | `AutonomousEngine.run_task` calls `enforce_execution_budget` every iteration (`test_phase_o_integration.py` PASSED) |
| **N-3** Optional worker profile | **Closed** | `deploy/community/docker-compose.yml` defines `profiles: ["worker"]` depending only on `postgres` + `migrate` (`test_phase_o_integration.py` PASSED) |
| **N-4** Memory lifecycle UI | **Closed** | `KnowledgeMemoryPage.jsx` wired to `deduplicateMemoryApi` + `cleanupMemoryApi` preview & confirmed purge |
| **N-5** Task timeline UI | **Closed** | `TaskDetailPage.jsx` wired to `fetchTaskTimelineApi` inside `Events & Logs` |
| **N-6** Env & Compose docs | **Closed** | `deploy/community/.env.example` and `README.md` document readiness flags, `PHANTOMNET_MAX_*` budgets, and `--profile worker` |

## 3. Baseline Test Evidence (Already Executed)
- **Backend pytest (`task-2337`):** **58 passed, 0 failed** (exit `0`, `241.05s`)
- **Frontend ESLint (`task-2338`):** exit `0`
- **Frontend Vite build (`task-2338`):** exit `0` (`3427` modules)
- **Frontend Vitest (`task-2338` + `task-2344`):** **12/12 files, 46/46 tests passed** (exit `0`)
- **Live Docker PG16 + Redis 7 Gate (`task-2277` at `ffd7ea2`):** **26/26 passed**, `ready_200`, `metrics_unified`, `POST_RESTART_PERSISTENCE_PASSED=TRUE`, `LOG_SECRET_CHECK=CLEAN`

## 4. Files That Must Not Be Modified / Excluded Pre-Existing Work
- `backend_api/shared/database.py` (pre-existing local diff)
- `main.py` (pre-existing local diff)
- `tests/test_studio_phase5.py` (pre-existing local diff)
- `backend_api/alembic/versions/a7b8c9d0e1f2_add_exploration_graph.py` (untracked, unreviewed)
- `backend_api/exploration_graph_service/` (untracked, unreviewed)
- `files.txt` (untracked scratch)

## 5. Out-of-Scope / Simulation-Only Boundaries
- Zero live traffic capture, scanning, exploitation, firewall modification, endpoint isolation, or automated blocking.
- All Autonomous Defence flows preserve `is_synthetic=true`, `is_simulated=true`, and `enforcement_enabled=false`.
