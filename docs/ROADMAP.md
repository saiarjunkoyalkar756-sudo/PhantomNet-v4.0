# PhantomNet Roadmap

## Implemented (`v0.1.0-alpha.1` + `v0.2` polish branch)
- PostgreSQL-first generic AI agent platform (22 linear Alembic migrations ending at `d4e5f6a7b8c0`).
- Fail-closed first-admin bootstrap (`POST /api/auth/bootstrap-admin` with `pg_advisory_xact_lock`).
- Post-login `/overview` routing with deep-link preservation and honest live vs. demo separation.
- Agent Studio (CRUD, edit/versioning, restore, templates, playground, per-agent usage, persistent conversations with idempotency & retry).
- Autonomous planner/worker runtime with pinned `agent_snapshot`, explicit `plan_source` (`llm` vs `deterministic_fallback` vs `reconcile`), dependency validation, quiet-mode fingerprinting, untrusted-memory prompt framing, worker lease-ownership checks (`worker.lease_lost`), retry-backoff tolerance, deduplicated completion memory, checkpoints, append-only `execution_events`, and SSE replay.
- Visual Workflow Builder with DAG/cycle validation & accessible Graph/List Dual Graph Explorer.
- Keyword/tag persistent memory (CRUD including `DELETE`, `/memory/search` route-ordering fix), safe productivity tool registry, and secret-free provider status (`gemini`, `openai`, `ollama`).
- Community Docker Compose stack (`postgres:16-alpine`, `redis:7-alpine`, one-shot `migrate`, `backend`, `frontend`).

## Planned / Future
- True token-by-token provider SSE streaming in Conversations and Playground.
- Optional `pgvector` semantic memory adapter behind the existing keyword/tag fallback.
- Dedicated backend-backed generic `findings` and cross-task `approvals` tables.
- Multi-replica distributed worker queue & scheduler (current release is single-replica in-process).
- Custom workflow-graph runtime execution.

## Explicitly Out of Scope (Core Platform)
- Mandatory Neo4j or paid SaaS dependencies.
- Offensive cybersecurity / exploit execution capabilities in the general-purpose agent engine.
