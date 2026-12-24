# PhantomNet Self-Hosting Guide

See [OPEN_SOURCE_SELF_HOSTING.md](./OPEN_SOURCE_SELF_HOSTING.md) for the complete, verified Docker Compose quick start, environment variable reference, one-time `POST /api/auth/bootstrap-admin` flow, backups, upgrades, and optional `--profile streaming` / `--profile neo4j` profiles.

## Summary
- **Default stack (`deploy/community/docker-compose.yml`):** PostgreSQL 16, Redis 7, one-shot `migrate` service (`alembic upgrade head` → `d4e5f6a7b8c0`), FastAPI backend, React 19 + Nginx frontend.
- **No Neo4j or Redpanda required** for the general-purpose AI agent platform.
- **Single-node alpha:** `BackgroundExecutionManager` runs in-process (single replica).
