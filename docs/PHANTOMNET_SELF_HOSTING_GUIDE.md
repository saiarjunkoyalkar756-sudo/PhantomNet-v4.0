# PhantomNet Self-Hosting Guide (Single-Node Community Edition)

## Prerequisites
- Docker Engine 24+ and Docker Compose v2+
- PostgreSQL 16 and Redis 7 (provided by Compose)
- Strong local values in `deploy/community/.env` (never commit `.env`)

## Startup
```bash
cp deploy/community/.env.example deploy/community/.env
# Edit deploy/community/.env with strong secrets
docker compose -f deploy/community/docker-compose.yml --env-file deploy/community/.env up -d --build
```

Optional separate worker replica:
```bash
docker compose -f deploy/community/docker-compose.yml --env-file deploy/community/.env --profile worker up -d --build
```

## Migrations & Health Checks
- Alembic head: `a7b8c9d0e1f2`
- Health: `GET /health`
- Readiness: `GET /ready` (optional `kafka`/`neo4j` are excluded unless configured)
- Metrics: `GET /metrics` (unified HTTP + runtime metrics with bounded labels)

## First-Admin Bootstrap
- Normal registration always creates `role=user`.
- Initial admin requires `PHANTOMNET_BOOTSTRAP_TOKEN` and `POST /api/auth/bootstrap-admin` (disabled when unset, locked after first admin exists).

## Backup & Restore
1. Back up PostgreSQL via `pg_dump -Fc` before upgrades.
2. Restore into a clean DB using `pg_restore` and verify `alembic current` matches head before starting workers.
