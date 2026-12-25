# PhantomNet Phase AQ — Architecture Decisions

## ADR-AQ-1: Redis-Backed Distributed Rate Limiting with Local Fallback
- **Decision:** Reuse optional `REDIS_URL` as SlowAPI `storage_uri` when configured and reachable; retain in-memory fallback for single-node local dev.
- **Constraint:** Never block API startup if Redis is absent in development; fail closed or emit loud warning in `production`.

## ADR-AQ-2: Pluggable `SecretProvider` Interface
- **Decision:** Wrap `backend_api/shared/secret_manager.py` behind a `SecretProvider` protocol (`EnvSecretProvider` default, optional Vault/KMS adapters installed lazily).
- **Constraint:** Keep `validate_secrets()` conditional on `NEO4J_PASSWORD` when `PHANTOMNET_GRAPH_BACKEND=postgres`.

## ADR-AQ-3: Encrypted Off-Host Backup & Explicit RPO/RTO Targets
- **Decision:** Keep PostgreSQL `pg_dump -Fc` as baseline, add optional client-side encryption + object-store upload hooks (S3-compatible), and publish conservative initial targets only after measured restore drills.

## ADR-AQ-4: Sustained PG16 Load Harness (No Invented Benchmarks)
- **Decision:** Separate local diagnostic SQLite benchmarks (`benchmark_synthetic_runtime.py`) from true multi-process PG16 + Redis 7 load testing; never extrapolate SQLite timings to production capacity.

## ADR-AQ-5: Preserve Simulation-Only Safety Boundary
- **Decision:** All pre-GA hardening improves platform reliability, security, and governance **without** activating live network surveillance, scanning, blocking, or autonomous real-world enforcement (`enforcement_enabled=false`).
