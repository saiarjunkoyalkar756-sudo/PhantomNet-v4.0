# PhantomNet Pre-GA Readiness Matrix

| Pre-GA Area | Current Status | Key File(s) | Blocker for GA? |
| --- | --- | --- | --- |
| Distributed rate limiting | **Implemented & verified locally** (Redis `storage_uri` + 2-process `limits` test PASS) | `backend_api/gateway_service/main.py:235`, `scripts/verify_rate_limit_multiprocess.sh` | **Resolved locally** (prod proxy/quotas TBD) |
| Secret-provider abstraction (KMS/Vault) | **Implemented (`env`/`file` + conditional Neo4j)**; external KMS/Vault adapter pending | `backend_api/shared/secret_manager.py`, `tests/test_aq_secret_provider.py` | **Partial (KMS pending)** |
| Off-host encrypted backups & RPO/RTO | **Full catalog local drill verified** (68 tables, 414 indexes, 829 constraints, 45 sequences, SHA-256); off-host upload/encryption pending | `scripts/backup_restore_verify.sh`, `docs/PHASE_AQ3_BACKUP_ARCHITECTURE.md` | **Partial (off-host pending)** |
| Sustained PG16 multi-node scalability | **Partially implemented** (2-process Redis + SQLite bench) | `scripts/verify_redis_multiprocess.sh`, `scripts/benchmark_synthetic_runtime.py` | **Yes (P1)** |
| Independent security / pentest | **Designed, not verified** (checklist only) | `docs/PHANTOMNET_SECURITY_CHECKLIST.md` | **Yes (P0)** |
| Alerting rules, SLOs & incident runbooks | **Partially implemented** (metrics/ready exist) | `backend_api/runtime/observability.py` | **Yes (P1)** |
| Zero-downtime upgrade & rollback drill | **Partially implemented** (Compose single-node verified) | `deploy/community/docker-compose.yml`, `docs/PHANTOMNET_SELF_HOSTING_GUIDE.md` | **Yes (P1)** |
| Local simulation-only alpha platform | **Independently verified (Phase AP PASS)** | `docs/PHASE_AP_INDEPENDENT_FINAL_ACCEPTANCE_AUDIT.md` | No |
| Real-world autonomous defence | **Out of scope / Not implemented** | `backend_api/governance/integration_contracts.py` | N/A |
