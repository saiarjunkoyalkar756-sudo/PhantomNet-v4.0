# PhantomNet Remaining Blockers (Pre-GA)

| Priority | Blocker | Type | Required Next Step |
| --- | --- | --- | --- |
| **Resolved locally** | AQ-1 2-process Redis rate-limit check | Multi-replica | `AQ1_TWO_PROCESS_REDIS_RL=PASS`; prod proxy header/quotas remain operator config |
| **P0** | External KMS/Vault `SecretProvider` adapter | Security / Config | `env`/`file` + conditional Neo4j done; connect KMS/Vault when authorized |
| **P0** | Off-host encrypted backup upload & measured RPO/RTO | Disaster Recovery | Full 68-table/414-index/829-constraint/45-sequence local drill done; add encrypted S3 upload |
| **P0** | Independent external penetration test | Security Assurance | Engage external assessor after AQ-1/2/3 |
| **P1** | `Tenant.created_at` naive vs aware mismatch under `asyncpg` (`AQ4-1`) | PostgreSQL ORM | Align column/default in `database.py` (protected; awaits approval) |
| **P1** | Sustained multi-hour / multi-node PostgreSQL 16 soak test | Scalability | Bounded 75-op PG16 test PASS (`AQ4`); multi-hour HTTP/SSE soak pending |
| **P1** | CI SCA/SBOM scanning & live alert rules | Ops / Supply Chain | Add `pip-audit`/`npm audit` & Prometheus alert rules |
| **Out of Scope** | Real-world autonomous attack prevention / live enforcement | Product Safety | Separate future authorized programme |
