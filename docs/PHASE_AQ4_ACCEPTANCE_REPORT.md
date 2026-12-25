# PhantomNet Phase AQ-4 — Acceptance Report

## Verdict
**`CONDITIONAL PASS` — Single-Node PostgreSQL 16 Benchmark Verified; 1 Real Defect Found (`AQ4-1`)**

## Evidence
- Live PG16 concurrent benchmark (`scripts/benchmark_pg16_sustained.sh`, `task-3124`): **`AQ4_PG16_LOAD=PASS errors=0 total_ops=75 duration_sec=1.71 throughput_ops_s=43.97 active_conns=8`** (`exit 0`).
- Zero cross-tenant data leakage across 20 repeated isolation assertions (`len(t1_runs)==10`, `len(t2_runs)==0`).
- Finding `AQ4-1` (`Tenant.created_at` naive vs aware mismatch under `asyncpg`) honestly surfaced and documented without weakening tests or touching protected `database.py`.

## Restrictions Confirmed
- Disposable local PostgreSQL 16 only; zero production access.
- Simulation-only defence posture (`enforcement_enabled=false`).
- Zero commits, pushes, tags, releases, or deployments.
