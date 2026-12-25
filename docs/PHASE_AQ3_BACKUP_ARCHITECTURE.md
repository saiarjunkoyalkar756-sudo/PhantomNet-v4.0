# PhantomNet Phase AQ-3 — Backup & Disaster Recovery Architecture

**Status:** Design & specification only — **off-host backup automation is NOT implemented yet**.
**Baseline:** `feat/platform-v0.2-polish` at `b3ceb32aa18043528227ce418a7a08f722e31cc8`

## 1. Existing Implementation (`scripts/backup_restore_verify.sh`)
- **Verified:** Disposable PostgreSQL 16 `alembic upgrade head` (`a7b8c9d0e1f2`, 68 tables) → seeds 2 isolated tenants across `tenants`, `task_sessions`, `graph_nodes`, and `execution_events` → `pg_dump -Fc` → clean `phantomnet_restored` DB → `pg_restore --no-owner` → asserts table count equality (`68 == 68`), `alembic_version`, row counts, tenant isolation, and provenance (`FULL_SCHEMA_BACKUP_RESTORE=PASS`).
- **Not yet verified by current script:** Explicit `pg_indexes` / `information_schema.table_constraints` / `pg_sequences` diffing, checksum verification, encrypted artifact storage, off-host upload, retention pruning, corrupt-artifact rejection, or measured RPO/RTO.

## 2. Target Provider-Neutral Backup Architecture
```text
PostgreSQL 16 -> pg_dump -Fc -> SHA-256 manifest -> client-side encryption (age/KMS)
              -> off-host S3-compatible bucket (versioning + optional Object Lock)
              -> retention policy worker -> scheduled restore drill in clean DB
```
- **Catalog metadata (no secrets):** `backup_id`, `created_at`, `alembic_head`, `size_bytes`, `sha256`, `encryption_key_id`, `storage_uri_redacted`, `verification_status`.
- **Storage outage handling:** Retain local spool copy until upload + checksum verification succeeds; emit failure metric/alert on missed schedule or failed upload.
- **Restore authorization:** Restore into production requires human operator approval + audit log record; automated drills always target disposable isolated databases.
