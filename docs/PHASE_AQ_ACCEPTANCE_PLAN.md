# PhantomNet Phase AQ — Pre-GA Acceptance Plan

## Proposed Execution Order (Dependency-Safe)
1. **AQ-1 Distributed Rate Limiting:** Wire SlowAPI Redis storage + 2-process limit enforcement test.
2. **AQ-2 Conditional `validate_secrets()` & `SecretProvider` Protocol:** Add pluggable secret provider + Vault/KMS contract tests + conditional `NEO4J_PASSWORD`.
3. **AQ-3 Backup/Restore Automation & Catalog Diff:** Extend `scripts/backup_restore_verify.sh` to verify `pg_indexes` and `table_constraints`, add encryption/off-host upload hooks, and record measured restore time.
4. **AQ-4 CI SCA / Dependency Scanning:** Add automated CVE/dependency audit workflow for Python and npm manifests.
5. **AQ-5 Sustained PG16 + Redis 7 Load Test:** Run reproducible bounded HTTP + worker + PG16 load test in disposable WSL2 Compose stack and record actual p50/p95/p99, throughput, and error rates.
6. **AQ-6 Monitoring Rules & Upgrade/Rollback Runbook:** Add Prometheus alert rules and tested Compose upgrade/rollback drill.
7. **AQ-7 Independent External Security Assessment:** Engage independent third-party penetration tester once AQ-1 through AQ-6 pass.

## Measurable Exit Gates
- Zero P0 security or tenant-isolation findings open.
- Combined rate limit holds across 2 independent gateway processes sharing Redis.
- Full-schema backup restores with matching tables, indexes, constraints, Alembic head, and tenant row counts.
- Measured p95 latency and error rate documented from live PG16 load test.
- External pentest report reviewed and critical/high items remediated.
- `enforcement_enabled=false` invariant remains untouched throughout.
