# PhantomNet Operations Runbook

## 1. Startup & Readiness Checks
1. Verify `DATABASE_URL`, `JWT_SECRET_KEY`, `DB_PASSWORD` are set (never log values).
2. Run `python -m alembic -c backend_api/alembic.ini upgrade head`.
3. Confirm `GET /health` returns `200`, `GET /ready` returns `200`, and `GET /metrics` serves unified HTTP + runtime metrics.

## 2. Redis Outage (`process_local_fallback`)
- Symptoms: Logs emit fallback warning; `runtime_metrics.snapshot()["state_mode"] == "process_local_fallback"`.
- Action: Inspect Redis connectivity; platform stays usable in single-node mode. Note rate limiting remains process-local until AQ-1 is implemented.

## 3. Provider Circuit Breaker Open
- Symptoms: Provider health shows `state="open"` with `last_error_code`.
- Action: Check upstream quota/availability; pool automatically probes `half_open` after cooldown and falls back safely.

## 4. Expired Worker Lease Recovery
- Action: Confirm `--profile worker` container is running; expired leases are reclaimed cleanly via PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED`.

## 5. Backup & Restore Drill
- Run `bash scripts/backup_restore_verify.sh` against disposable PostgreSQL 16 (never production).
