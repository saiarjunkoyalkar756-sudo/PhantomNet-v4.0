# PhantomNet Phase AQ — Pre-GA Gap Assessment

**Baseline:** Branch `feat/platform-v0.2-polish`, commit `b3ceb32aa18043528227ce418a7a08f722e31cc8`
**Scope:** Read-only assessment & planning. Zero runtime changes, zero migrations, zero live enforcement.

---

## 1. Shared Rate-Limit Architecture (`P0 — Release Blocker for Multi-Replica GA`)
- **Existing implementation:** `backend_api/gateway_service/main.py:234-246` instantiates `limiter = Limiter(key_func=get_remote_address)` without `storage_uri`.
- **Verified:** Single-process in-memory rate limiting is wired on `app.state.limiter`.
- **Incomplete:** Counters are process-local — behind a load balancer with `N` replicas, an attacker effectively gets `N × limit`.
- **Dependencies:** Optional Redis (`REDIS_URL`) already used by `SharedRuntimeState`.
- **Risk:** Brute-force/abuse bypass across horizontally scaled API replicas.
- **Required evidence:** SlowAPI configured with `storage_uri=REDIS_URL` (graceful local fallback when unset) + 2-process Redis rate-limit test showing combined limit enforcement.

## 2. Secret-Provider Abstraction & KMS/Vault (`P0 — Release Blocker for Multi-Tenant Prod`)
- **Existing implementation:** `backend_api/shared/secret_manager.py:1-87` reads `os.getenv`, enforces fail-closed validation in `production`/`staging`, blocks known weak defaults (`changeme`), and enforces minimum lengths (`JWT_SECRET_KEY >= 32`, passwords `>= 8`).
- **Verified:** Startup validation & secret scrubbing (`scrub_sensitive_text`, `scrub_trace_payload`).
- **Incomplete:** No pluggable KMS/Vault backend (AWS Secrets Manager, HashiCorp Vault, GCP Secret Manager) and no automated key rotation.
- **Note:** `CRITICAL_SECRET_KEYS` still lists `NEO4J_PASSWORD` unconditionally in `validate_secrets()` — should align with conditional Neo4j mode in `production`.
- **Required evidence:** `SecretProvider` protocol with `EnvSecretProvider` default + mocked Vault/KMS adapter tests + rotation runbook.

## 3. Off-Host Backup, Retention & Recovery Objectives (`P0 — Release Blocker for GA`)
- **Existing implementation:** `scripts/backup_restore_verify.sh` verifies full 68-table Alembic (`a7b8c9d0e1f2`) `pg_dump -Fc` / `pg_restore` against disposable PG16.
- **Verified:** Local schema/data/tenant/provenance restore succeeds (`FULL_SCHEMA_BACKUP_RESTORE=PASS`).
- **Incomplete:** No scheduled off-host backup upload (S3/GCS/B2), encryption at rest, retention/pruning policy, `pg_indexes`/`table_constraints` diff assertion, or measured RPO/RTO drill.
- **Required evidence:** Automated encrypted backup script + restore-from-object-store drill measuring actual RTO/RPO.

## 4. Sustained PostgreSQL Performance & Multi-Node Scalability (`P1 — Release Blocker for High-Scale GA`)
- **Existing implementation:** `scripts/benchmark_synthetic_runtime.py` measures in-memory SQLite (`eval_lab_18_avg_ms=8.10`, `intel_cycle_avg_ms=134.64`, `heap_peak_mb=6.64`); `scripts/verify_redis_multiprocess.sh` tests 2 OS processes vs Redis 7.
- **Verified:** Single-node functionality & 2-process Redis shared counter/circuit-breaker sync.
- **Incomplete:** No sustained concurrent HTTP + PostgreSQL 16 load benchmark (pool saturation, p95/p99 latency, worker throughput under contention).
- **Required evidence:** Reproducible load test against disposable PG16 + Redis 7 reporting RPS, p50/p95/p99, error rate, and DB pool metrics.

## 5. Independent Security Assessment (`P0 — Release Blocker for Public/Enterprise GA`)
- **Existing implementation:** `docs/PHANTOMNET_SECURITY_CHECKLIST.md` documents internal controls and threat model.
- **Verified:** Internal controls (RBAC, non-self approval, tenant scoping, secret redaction, `<untrusted_memory_data>`, `enforcement_enabled=false`).
- **Incomplete:** No independent third-party penetration test, no automated SCA/CVE CI gate, and no Postgres RLS defence-in-depth.
- **Required evidence:** External pentest report + remediated findings + CI dependency-scanning workflow.

## 6. Monitoring, Observability & Incident Governance (`P1 — Operational Readiness`)
- **Existing implementation:** Unified `/metrics`, `/ready`, `/health`, trace IDs, and `SharedRuntimeState` auto-attached in `gateway_service/main.py:gateway_startup`.
- **Verified:** Bounded-label Prometheus metrics and graceful `process_local_fallback`.
- **Incomplete:** No Prometheus alert rules, Grafana dashboard templates, SLO/error-budget definitions, or on-call escalation runbooks.
- **Required evidence:** Versioned alert-rule configs + operational runbooks covering Redis outage, PG lag, worker lease expiry, and provider circuit-open events.

## 7. Deployment, Upgrade, Rollback & Recovery (`P1 — Operational Readiness`)
- **Existing implementation:** `deploy/community/docker-compose.yml`, `.env.example`, `docs/PHANTOMNET_SELF_HOSTING_GUIDE.md`.
- **Verified:** Single-node Compose deployment and Alembic `upgrade -> downgrade d9e0f1a2b3c4 -> upgrade` cycle.
- **Incomplete:** No zero-downtime migration guide, automated rollback script, or multi-replica Kubernetes/Helm manifests.
- **Required evidence:** Documented & tested upgrade/rollback procedure on disposable Compose stack.
