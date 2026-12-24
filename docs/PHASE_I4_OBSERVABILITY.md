# Phase I4 — Observability, Tracing, Metrics & Execution Budgets

> **Status:** Implemented in `backend_api/runtime/observability.py` with zero database migrations and no mandatory Redis or external observability stack.

## 1. Correlation & Distributed Tracing
- **HTTP Middleware (`gateway_service/main.py`)**: reads or generates `X-Trace-ID` / `X-Correlation-ID` on every incoming request, binds it via `contextvars`, and echoes `X-Trace-ID` on the response.
- **Persistence & Continuity**:
  - `ExecutionEventRepository.append_event` automatically attaches `payload["trace_id"]` and recursively redacts sensitive keys (`authorization`, `api_key`, `password`, `secret`, `token`) and API key patterns via `scrub_trace_payload`.
  - `durable_worker.claim_next_task` preserves/initializes `checkpoint["trace_id"]` across worker boundaries.
  - `DagWorkflowExecutor` propagates `checkpoint["trace_id"]` across all topological layers and node execution events.
  - `PlatformManager.save_checkpoint` preserves `trace_id` and `budget_status` across lifecycle transitions.
- **Timeline API**: `GET /api/platform/tasks/{task_id}/timeline` (tenant-scoped, optional `?trace_id=` filter).

## 2. Prometheus-Compatible Metrics
- Exposed at `GET /metrics` (`text/plain; version=0.0.4; charset=utf-8`) and JSON snapshot at `GET /api/platform/metrics/runtime`.
- **Bounded labels only** (never tenant IDs, user IDs, API keys, or arbitrary task names):
  - `phantomnet_queue_depth` (gauge)
  - `phantomnet_active_workers` (gauge)
  - `phantomnet_tasks_total{status}`
  - `phantomnet_lease_events_total{event}`
  - `phantomnet_provider_calls_total{provider,outcome}`
  - `phantomnet_budget_exhausted_total{reason}`
  - `phantomnet_dag_executions_total{outcome}`
  - `phantomnet_dag_duration_seconds_{sum,count}`
  - `phantomnet_planner_latency_seconds_{sum,count}`

## 3. Execution Budgets
Configured via env vars (or per-task `checkpoint["budget"]`):
- `PHANTOMNET_MAX_TASK_DURATION_SEC` (default `120.0`)
- `PHANTOMNET_MAX_WORKFLOW_DURATION_SEC` (default `300.0`)
- `PHANTOMNET_MAX_AGENT_TURNS` (default `24`)
- `PHANTOMNET_MAX_TASK_TOKENS` (default unset)
- `PHANTOMNET_MAX_TENANT_TOKENS` (default unset)

Token accounting reads directly from `ProviderUsageRow` (single source of truth), so retries and worker recovery never double-count tokens. One tenant cannot consume another tenant's budget. Summary endpoint: `GET /api/platform/budgets/summary`.

## 4. Limitations
- Metrics registry is **in-process** per worker/API process; multi-replica scraping requires scraping each replica or a future aggregator.
- Budget checks run between DAG layers (in-flight nodes in the current layer finish cleanly before terminating).
