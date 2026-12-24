# Phase V — Production Scalability & Deployment Assessment

## Current Verified Architecture (Single-Node Alpha)
- **API:** Stateless FastAPI container (JWT auth, PostgreSQL-backed persistence).
- **Worker:** Optional independent container (`--profile worker`) executing `backend_api.runtime.durable_worker` with PostgreSQL `FOR UPDATE SKIP LOCKED` leases (verified live in Phase R `task-2399`).
- **Database:** PostgreSQL 16 (primary source of truth; single Alembic head `a7b8c9d0e1f2`).
- **Optional Services:** Redis 7 (rate limiting; toggleable via `PHANTOMNET_REQUIRE_REDIS`), Redpanda/Kafka (`--profile streaming`, `PHANTOMNET_ENABLE_KAFKA`), Neo4j (`--profile neo4j`, `PHANTOMNET_ENABLE_NEO4J`).

## Multi-Replica Bottlenecks & Required Pre-GA Work
1. **In-process metrics & circuit breakers:** `RuntimeMetrics` and `ProviderFailoverPool` breaker states are per Python worker process. Move to a shared Redis/metrics aggregator for horizontal API/worker scaling.
2. **Database backups & DR:** Add scheduled `pg_dump` / PITR procedures and tested restore drills before production hosting.
3. **Production secret management:** Replace `.env` file injection with external KMS/vault injection in production topologies.
4. **TLS & reverse proxy:** Deploy behind TLS-terminating reverse proxy; never bind internal Postgres/Redis ports publicly.
5. **External threat model:** Complete before exposing multi-tenant public access.
