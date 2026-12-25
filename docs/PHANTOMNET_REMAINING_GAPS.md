# PhantomNet — Remaining Gaps

**Date:** 2026-12-25  
**Branch:** `feat/platform-v0.2-polish`

## 1. Real-World Defence Gaps (By Design / Out of Scope for v0.2)
1. **Live telemetry ingestion:** `telemetry_replication` is disabled. No live EDR, SIEM, Zeek, Suricata, or NetFlow ingestion is active.
2. **Real-world autonomous enforcement/blocking:** All active-response adapters (`endpoint_containment`, `aws_security_group_containment`, `wazuh_active_response`) are disabled by default (`enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`).
3. **Real-world ML/LLM detection benchmarking:** `BUILTIN_LAB_SCENARIOS` in `evaluation_lab.py` are deterministic offline fixtures verifying governance/QA logic, not real attacker detection rates.

## 2. Production Infrastructure Gaps
4. **External KMS / Vault secret management:** `EnvSecretProvider`, `FileSecretProvider`, and Fernet-encrypted `provider_config_store.py` are implemented locally; external KMS/Vault integration is not yet connected.
5. **HMAC containment-audit signing:** `GET /health` reports `containment_audit: degraded` (`hmac_execution_audit_not_configured`) until an HMAC signing key is configured.
6. **Off-host encrypted backup & RPO/RTO validation:** Local 68-table PG16 dump/restore passes (`FULL_SCHEMA_BACKUP_RESTORE=PASS`), but automated off-host S3/object-storage upload and timed RTO drills are still pending.
7. **Multi-node / sustained soak testing:** Single-node benchmarks and 2-process Redis tests pass; sustained multi-hour, multi-replica HTTP + SSE + PostgreSQL 16 load testing is not yet completed.
8. **CI SCA/SBOM & independent external penetration test:** Required before any public production GA release.

## 3. Minor Engineering Follow-Ups
9. **Protected `database.py` timezone mismatch (`AQ4-1`):** `Tenant.created_at` naive vs offset-aware timestamp alignment under `asyncpg` remains open in protected `backend_api/shared/database.py`.
10. **Optional dependency monitor noise:** `health_monitor` logs periodic `KAFKA_UNAVAILABLE` and `NEO4J_UNAVAILABLE` in community stacks that run PostgreSQL + Redis only.
11. **`aiosqlite` batch cursor flake:** `test_phase_r_integration.py` failed once in the sequential 22-file SQLite batch run and passed `2/2` in isolation.
12. **Deferred Community Edition tables:** Generic `/findings` and cross-task `/approvals` queues remain honestly marked deferred in Community Edition.
13. **Minor browser a11y warnings:** A small number of form inputs lack explicit `id`/`name` attributes.
