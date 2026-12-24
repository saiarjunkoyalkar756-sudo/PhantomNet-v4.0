# Phase M1 — Fresh Docker Integration Gate Report

## Final Verdict: **CONDITIONAL PASS**
All core self-hosted product journeys, PostgreSQL 16 migrations, Redis 7 connectivity, authentication/RBAC, DAG execution, trace continuity, hybrid memory lifecycle, governed simulation scenarios, post-restart persistence, and log secret checks **passed**. Two real non-critical integration findings were discovered and are documented below.

*(This report does not claim production HA readiness.)*

---

## 1. Repository & Environment Identity
- **Branch:** `feat/platform-v0.2-polish`
- **HEAD:** `91b8101` (11 local commits ahead of immutable baseline `v0.1.0-alpha.1` → `0a98349`)
- **Host / Runtime:** WSL2 Ubuntu, Docker `29.1.3`, Docker Compose `v5.1.4`
- **Isolated Compose Project:** `phantomnet-m1-gate` (ports `18001` backend, `13000` frontend)
- **Service Versions:**
  - PostgreSQL: `16.16` (`postgres:16-alpine`)
  - Redis: `7.4.12` (`redis:7-alpine`)
  - Migrations: `phantomnet-m1-gate-migrate-1` exited `0` (clean upgrade to head)
- **Preserved Unrelated Stacks:** `phantomnet-smoke` and `dograh-*` were untouched.

---

## 2. Verified End-to-End Results (All Live in Docker)
| Check | Result | Detail |
|---|---|---|
| `GET /health` | PASS | HTTP `200` |
| `X-Trace-ID` header echo | PASS | `trc_m1_health_01` echoed |
| `GET /ready` (core deps) | CONDITIONAL | `database: healthy`, `redis: healthy`, `graph_backend: ready (postgres)`; HTTP `503` due to optional `kafka`/`neo4j` listed in `required_dependencies` |
| `GET /metrics` | CONDITIONAL | HTTP `200`, served by `service_factory.py` HTTP metrics (shadows Phase I4 runtime metrics route) |
| `GET /api/platform/metrics/runtime` | PASS | `dag_duration_seconds.count = 1` |
| `GET /api/platform/budgets/summary` | PASS | `tenant_tokens_used = 0` |
| Frontend served (`:13000/`) | PASS | HTTP `200` HTML |
| `POST /api/auth/bootstrap-admin` | PASS | HTTP `201`, `role = admin` |
| Repeat bootstrap blocked | PASS | HTTP `409` |
| Admin login + normal user register/login | PASS | HTTP `200` |
| RBAC write denial for `role=user` | PASS | HTTP `403` on scenario run |
| Create agent | PASS | HTTP `201` (`fd308da0-ead0-49b7-ba98-8c8873ed3586`) |
| DAG cycle rejection (`/workflows/validate`) | PASS | `valid = false` |
| Diamond DAG execution (`/workflows/execute`) | PASS | HTTP `202` → polled `completed` (`da70c33b-a9f6-4d2d-8da1-80d8c47a9507`) |
| Task trace timeline (`/tasks/:id/timeline`) | PASS | `trace=trc_49e242ad83dd456896927703`, `13` events |
| Memory create + hybrid search (`/memory/search`) | PASS | `count = 2`, `match_mode = keyword_and_tag`, `score_breakdown` present |
| Memory deduplicate / compact / cleanup dry-run | PASS | `groups = 1`, compacted ID created, `dry_run = true` |
| Scenario run + idempotency | PASS | HTTP `201`, `is_synthetic = true`, duplicate returned `deduplicated = true` |
| Scenario human approve + simulated verification | PASS | `status = simulated`, `verification.is_simulated = true` |
| Scenario double-approve rejection | PASS | HTTP `409` |
| Post-restart persistence (`backend` + `frontend`) | PASS | Completed DAG task, simulated scenario, and memories survived restart |
| Backend log secret leak check | PASS | `LOG_SECRET_CHECK=CLEAN` (neither bootstrap token nor JWT secret leaked) |

---

## 3. Discovered Findings (Remediated in Phase M2)
1. **Medium — `/metrics` route shadowing (FIXED in Phase M2):** `service_factory.py` registers `@app.get("/metrics")` before `gateway_service/main.py`, so Prometheus scraping `/metrics` previously saw HTTP request metrics only. Phase M2 appends `runtime_metrics.render_prometheus()` directly inside `service_factory.py` and removes the shadowed duplicate route from `gateway_service/main.py`.
2. **Medium — `/ready` reports HTTP `503` in default community mode (FIXED in Phase M2):** `required_dependencies` previously hardcoded `["database", "kafka", "redis", "neo4j"]`. Phase M2 adds `resolve_gateway_required_dependencies()` so `kafka` and `neo4j` are required only when explicitly enabled, while keeping `GATEWAY_REQUIRED_DEPENDENCIES` unchanged for Phase 7 contracts.

---

## 4. Cleanup Confirmation
- Disposable `phantomnet-m1-gate` containers, network, and volumes removed via `docker compose -p phantomnet-m1-gate down -v --remove-orphans`.
- Temporary files `/tmp/m1_state.json`, `/tmp/ready.json`, `/tmp/phantomnet_m1_gate.env*` deleted.
- Pre-existing `phantomnet-smoke` and `dograh-*` containers/volumes remain intact.
- Git history, tags, and unrelated working-tree files remain untouched.
