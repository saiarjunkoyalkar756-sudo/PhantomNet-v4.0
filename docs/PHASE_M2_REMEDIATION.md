# Phase M2 — Remediation of Readiness & Metrics Findings

## Final Verdict: **PASS** (Fresh Disposable Docker PG16 + Redis 7 Gate)
Both Medium-severity integration findings discovered in Phase M1 have been fixed, regression-tested, and re-verified live inside a disposable PostgreSQL 16 + Redis 7 Docker Compose environment (`phantomnet-m2-gate`, cleaned up automatically on exit).

---

## 1. Root Causes & Fixes
1. **`/metrics` route shadowing**
   - **Root cause:** `backend_api/shared/service_factory.py` registered `@app.get("/metrics")` inside `create_phantom_service()`, shadowing the Phase I4 `@app.get("/metrics")` route added later in `backend_api/gateway_service/main.py`.
   - **Fix:** Merged Phase I4 `runtime_metrics.render_prometheus()` into `service_factory.py`'s single `/metrics` handler and removed the shadowed duplicate route from `gateway_service/main.py`. Preserves all HTTP request metrics (`phantomnet_http_requests_total`, `4xx`, `5xx`, `duration_seconds_sum`) alongside all bounded-label Phase I4 runtime metrics (`phantomnet_queue_depth`, `phantomnet_active_workers`, `phantomnet_dag_executions_total`, `phantomnet_dag_duration_seconds`, `phantomnet_planner_latency_seconds`, etc.).
2. **`/ready` false HTTP `503` in community mode**
   - **Root cause:** `gateway_service/main.py` always passed `GATEWAY_REQUIRED_DEPENDENCIES = ("database", "kafka", "redis", "neo4j")`, causing `/ready` to return HTTP `503` even when PostgreSQL and Redis were healthy in community deployments where Kafka/Neo4j are optional.
   - **Fix:** Added `resolve_gateway_required_dependencies()` in `backend_api/shared/control_plane_contracts.py` and wired it into `gateway_service/main.py`. PostgreSQL (`database`) is always required; Redis is required by default (unless `PHANTOMNET_REQUIRE_REDIS=false`); Neo4j is required only when `PHANTOMNET_GRAPH_BACKEND=neo4j` or `PHANTOMNET_ENABLE_NEO4J=true`; Kafka/Redpanda is required only when `PHANTOMNET_ENABLE_KAFKA=true` / `PHANTOMNET_REQUIRE_KAFKA=true` / `KAFKA_REQUIRED=true`. Left `GATEWAY_REQUIRED_DEPENDENCIES` unchanged for Phase 7 enterprise contract compatibility.

---

## 2. Verification Results (All Exit `0`)
- **Backend pytest (`task-2268`):** **51 passed, 0 failed** (`29.90s`, exit `0`):
  - `tests/test_phase_m2_readiness_metrics.py`: **3/3** (dependency modes, unified single `/metrics` route, community `200` vs PG/Redis/Neo4j/Kafka-enabled `503`)
  - `tests/test_phase7_self_hosted_deployment.py`: **8/8**
  - `tests/test_health_monitor_retirement.py`: **2/2**
  - `tests/test_release_blockers.py`: **8/8**
  - `tests/test_observability_phase_i4.py`: **5/5**
  - `tests/test_governance_scenario_phase_k.py`: **2/2**
  - `tests/test_memory_phase_j.py`: **5/5**
  - `tests/test_dag_workflow_phase_i3.py`: **7/7**
  - `tests/test_provider_pool_phase_i2.py`: **7/7**
  - `tests/test_durable_worker_phase_i1.py`: **4/4**
- **Fresh Docker PG16 + Redis 7 Gate (`task-2277`):** **exit `0`**, **26/26 live checks passed**, including:
  - `PASS [ready_200] http=200 required=['database', 'redis']`
  - `PASS [metrics_unified] status=200 has_http=True has_runtime=True`
  - `PASS [metrics_after_dag] dag counter incremented on /metrics`
  - `M2_ALL_PRE_RESTART_PASSED=TRUE`
  - `M2_POST_RESTART_PERSISTENCE_PASSED=TRUE`
  - `M2_LOG_SECRET_CHECK=CLEAN`

---

## 3. Remaining Limitations
- Runtime metrics and circuit breaker state remain **in-process** per Python worker/API process.
- Built-in DAG node handlers and defence scenarios remain deterministic and simulation-only.
- Pre-existing unrelated working-tree files (`backend_api/shared/database.py`, `main.py`, `tests/test_studio_phase5.py`, `a7b8c9d0e1f2_add_exploration_graph.py`, `backend_api/exploration_graph_service/`, `files.txt`) remain preserved and excluded from this commit.
