# Phase N — Independent Final Release-Candidate Audit

> **Scope:** Read-only code, wiring, config, and documentation audit of `feat/platform-v0.2-polish` at **`ffd7ea2`** (12 local commits ahead of immutable baseline `v0.1.0-alpha.1` → `0a98349`).
> **Safety:** Zero code edits, zero pushes, zero tags, zero deployments. `ARTEX` remains clean and untouched (`40936f8`).

---

## 1. Executive Summary
PhantomNet **has a working, end-to-end verified single-node self-hosted alpha** (PostgreSQL 16, Redis 7, unified `/metrics`, accurate `/ready`, auth/RBAC, Agent Studio, DAG validation/execution, trace timelines, hybrid memory, and governed simulation-only defence scenarios — verified live in Docker in Phase M2 with 26/26 checks passing and 51/51 backend tests passing).

However, an independent code-level grep audit confirms **several implemented Phase I1–L primitives are not yet wired into live production paths or documented in `.env.example` / `README.md`**. Nothing here breaks the single-node community alpha, and **no live cyber-enforcement capability exists or is claimed**.

---

## 2. Prioritized Gap Analysis (Evidence-Based)

| # | Severity | Finding | Evidence | Acceptance Criteria to Close |
|---|---|---|---|---|
| **N-1** | **High** | `ProviderFailoverPool` (Phase I2) has **zero runtime callers** — `AutonomousPlanner` and Studio calls still invoke single `LlmProviderClient`. | `git grep ProviderFailoverPool` matches only `backend_api/gateway_service/provider_pool.py`. | Wire an optional env-configured failover chain into `AutonomousPlanner` and Studio chat, recording `provider_used` & `fallback_reason` in `execution_events`. |
| **N-2** | **High** | `enforce_execution_budget` (Phase I4) is wired into `DagWorkflowExecutor`, **not** into `AutonomousEngine.run_task`'s free-form planner/worker loop. | `git grep enforce_execution_budget` matches only `dag_executor.py` and `observability.py`. | Invoke `enforce_execution_budget` per iteration inside `AutonomousEngine.run_task` (enforcing `max_task_duration_sec`, `max_agent_turns`, `max_task_tokens`, `max_tenant_tokens`). |
| **N-3** | **Medium** | `durable_worker.py` (Phase I1) is tested in PG16 two-process tests, but `deploy/community/docker-compose.yml` does **not** run a dedicated worker container; tasks execute inside the API process via `BackgroundExecutionManager`. | `git grep durable_worker deploy/` returns 0 matches. | Add an optional `--profile worker` service in community Compose (keeping single-node default simple) and document when to use it. |
| **N-4** | **Medium** | Memory lifecycle APIs (Phase J: `/memory/deduplicate`, `/memory/compact`, `/memory/cleanup`) have **no frontend UI controls**. | `git grep memory/compact dashboard_frontend/` returns 0 matches. | Add deduplicate/compact/cleanup-preview controls to `KnowledgeMemoryPage.jsx` with tenant-safe error/empty states. |
| **N-5** | **Medium** | `fetchTaskTimelineApi` (Phase I4) is exported in `platform.service.js` but **unused** by `TaskDetailPage.jsx`. | `git grep fetchTaskTimelineApi dashboard_frontend/` matches only `platform.service.js`. | Wire `fetchTaskTimelineApi` into a Trace Timeline panel on `TaskDetailPage.jsx` so operators can filter by `trace_id`. |
| **N-6** | **Medium** | `deploy/community/.env.example` and `README.md` do **not** yet document Phase I4 budget vars or Phase M2 readiness flags (`PHANTOMNET_ENABLE_KAFKA`, `PHANTOMNET_ENABLE_NEO4J`, `PHANTOMNET_REQUIRE_REDIS`, `PHANTOMNET_MAX_*`). | `git grep` on both files returned 0 matches. | Document all new env vars with safe defaults in `deploy/community/.env.example` and link from `README.md`. |
| **N-7** | **Low** | Pre-existing untracked `backend_api/exploration_graph_service/` and `a7b8c9d0e1f2_add_exploration_graph.py` remain unreviewed (sync/async session mismatch + missing DB-level FKs). | `git status --short` shows them untracked/excluded. | Either formally migrate/fix in a separate PR or archive/remove before `v0.2.0` release. |
| **N-8** | **Low** | In-process `RuntimeMetrics` (I4) and circuit-breaker state (I2) are per Python worker process; multi-replica coordination is deferred. | `observability.py`, `provider_pool.py`. | Document explicitly in release notes; add Redis-backed shared state only when multi-replica deployments are targeted. |
| **N-9** | **Low** | Built-in DAG node handlers (I3) and defence scenarios (K) are deterministic simulation-only; live node-by-node SSE overlays on `WorkflowBuilderPage.jsx` are deferred. | `dag_executor.py`, `scenario_service.py`, `WorkflowBuilderPage.jsx`. | Keep simulation-only boundary explicit; optionally add SSE node-status coloring in a UX polish pass. |

---

## 3. What Remains to Reach the Long-Term Product Vision
To evolve from a **verified single-node alpha (`v0.2-rc`)** to a mature **general-purpose autonomous AI platform with governed defence capabilities**:
1. **Close N-1 → N-6** (short, zero-migration hardening sprint — Phase O) so every built primitive is actually exercised end-to-end by users and operators.
2. **Real Tool/Connector Ecosystem (read-only/approved first):** typed MCP/webhook/document connectors with explicit per-tool approval gates and sandboxed execution budgets.
3. **Optional Dense Vector Retrieval:** opt-in `pgvector` adapter behind the existing `memory_service.py` interface (keeping zero-extension keyword+recency+confidence+provenance default).
4. **Multi-Replica Coordination:** optional Redis/Postgres-backed shared circuit breakers, metrics aggregation, and default Compose worker scaling.
5. **Governed Defence Expansion (only when explicitly authorized):** pluggable *read-only* external telemetry importers and policy-pack versioning, keeping human-in-the-loop approval gates and immutable audit trails mandatory.

---

## 4. Release-Candidate Recommendation
- **Ready for push & private RC review** of `feat/platform-v0.2-polish` (`ffd7ea2`) as a **single-node self-hosted alpha/RC**.
- **Not yet recommended as production GA** until N-1, N-2, N-6 (runtime wiring & env docs) and N-7 (decision on untracked exploration-graph WIP) are closed.
