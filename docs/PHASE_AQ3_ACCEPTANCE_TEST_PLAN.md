# PhantomNet Phase AQ-3 — Backup & Restore Acceptance Test Plan

**Status:** Specification only — tests to be implemented in the follow-up implementation milestone.

| Test ID | Scenario | Expected Result |
| --- | --- | --- |
| AQ3-01 | Full-schema backup artifact & SHA-256 manifest | Dump file non-empty; SHA-256 recorded and matches |
| AQ3-02 | Encrypted artifact round-trip (disposable key) | Decrypt succeeds with right key; fails with wrong key |
| AQ3-03 | Off-host upload contract (mocked S3 adapter) | Upload retried safely; outage preserves local spool + raises error |
| AQ3-04 | Retention calculation | Keeps exact daily/weekly/monthly count; never deletes locked backups |
| AQ3-05 | Full catalog comparison (`tables`, `pg_indexes`, `table_constraints`, `pg_sequences`) | Source and restored DB match 100% |
| AQ3-06 | `alembic_version` check | Matches `a7b8c9d0e1f2` (or current head) |
| AQ3-07 | Multi-tenant isolation & provenance after restore | 2 tenants remain separated; `evidence_ids` & `attributes->>'provenance'` intact |
| AQ3-08 | Corrupt / truncated dump rejection | Restore exits non-zero; marks drill FAILED |
| AQ3-09 | Measured RTO timing | Records exact elapsed seconds from restore start to health-check PASS |
