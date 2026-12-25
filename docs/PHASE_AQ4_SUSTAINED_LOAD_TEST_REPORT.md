# PhantomNet Phase AQ-4 — Sustained PostgreSQL 16 Load Test Report

**Environment:** Disposable `postgres:16-alpine` container (`phantomnet-aq4-pg`, port `55434`, Alembic head `a7b8c9d0e1f2`, 68 tables) via WSL2 Docker; SQLAlchemy `asyncpg` (`pool_size=10`, `max_overflow=10`).
**Script:** `scripts/benchmark_pg16_sustained.sh` (`task-3124`, **exit `0`**).

## Recorded Results (Real Measurements, Zero Errors)
- **Overall:** `AQ4_PG16_LOAD=PASS errors=0 total_ops=75 duration_sec=1.71 throughput_ops_s=43.97 active_conns=8`
- **Python heap (`tracemalloc`):** `current=1.45 MB`, `peak=1.92 MB`

| Workload | Ops | p50 (ms) | p95 (ms) | p99 (ms) | Error Rate |
| --- | --- | ---: | ---: | ---: | ---: |
| Concurrent tasks (create+complete, 2 tenants, concurrency=8) | 40 | `25.19` | `67.75` | `69.15` | `0%` |
| 18-scenario evaluation lab runs | 10 | `14.00` | `27.10` | `27.10` | `0%` |
| Full Phase AL/AM autonomous intelligence cycle | 5 | `168.87` | `242.92` | `242.92` | `0%` |
| Read-heavy history & tenant isolation queries | 20 | `22.23` | `40.42` | `49.85` | `0%` |

## Comparison vs Previous In-Memory SQLite Benchmark (`AO` / `AP`)
- SQLite (`scripts/benchmark_synthetic_runtime.py`): eval lab avg `5.48–8.10ms`, intel cycle avg `101.41–134.64ms`.
- PostgreSQL 16 (network + MVCC + fsync): eval lab `p50=14.00ms`, intel cycle `p50=168.87ms`. Higher latency is expected and honest due to real TCP round-trips and durable commits.

## Limitations & Untested Scenarios
- Single-node container workload (1.71s, 75 ops) — **NOT** a multi-hour or multi-node soak test.
- HTTP layer, SSE streaming under load, and multi-worker contention under 100+ concurrent clients remain untested.
