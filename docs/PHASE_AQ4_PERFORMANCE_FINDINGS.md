# PhantomNet Phase AQ-4 — Performance & Reliability Findings

## Finding AQ4-1 (P1 — Real PostgreSQL Defect Discovered)
- **Location:** `backend_api/shared/database.py` (`Tenant.created_at`, protected file — **not modified**)
- **Symptom:** `asyncpg.exceptions.DataError: can't subtract offset-naive and offset-aware datetimes` when inserting `Tenant(...)` using the ORM default (`datetime.datetime.now(datetime.timezone.utc)`) into PostgreSQL `TIMESTAMP WITHOUT TIME ZONE`.
- **Reproducibility:** 100% reproducible on PostgreSQL 16 + `asyncpg` (`task-3119`); silently masked on SQLite.
- **Recommended fix (for authorized follow-up):** Migrate `tenants.created_at` to `DateTime(timezone=True)` (`TIMESTAMPTZ`) or align default with column type.

## Finding AQ4-2 (P2 — Long-Running Soak Test Not Yet Run)
- Current PG16 test covers a bounded 75-op burst (`1.71s`, `0` errors). Multi-hour soak testing and full HTTP + SSE + multi-worker contention tests remain required before high-scale GA claims.
