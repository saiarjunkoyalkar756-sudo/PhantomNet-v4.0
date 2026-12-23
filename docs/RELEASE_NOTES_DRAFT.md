# PhantomNet — Release Notes Draft (`feat/modern-agent-platform`)

> **Status:** Draft pending Linux/Docker CI run on **PostgreSQL 16** and live authenticated browser E2E walkthrough.

## Highlights
- **General-Purpose AI Agent Platform:** Redesigned React 19 + Vite workspace with Dark & Light themes, Overview, AI Workspace, New Task, Tasks & Sessions, Task Detail (8 tabs with live SSE tailing), Agent Studio (My Agents, Templates, Playground, Conversations), Workflow Builder (React Flow), Dual Graph Explorer (D3 Context Graph + Execution Graph + Provenance Anchors), Knowledge & Memory (keyword & tag search), Tools UI, Model Providers status, and Activity & Logs.
- **Persistent Autonomous Runtime:** 10-state task lifecycle machine, sequential checkpoints, atomic DB-backed worker leases (`UPDATE ... WHERE status='pending'`), retries with exponential backoff, cooperative cancellation, expired-lease recovery, tracked `BackgroundExecutionManager` (`202 Accepted`), human-in-the-loop pause/respond/resume, and append-only `execution_events` enforced by ORM guards + PostgreSQL `BEFORE UPDATE OR DELETE` trigger.
- **PostgreSQL-First Storage (Neo4j Optional):**
  - Linear Alembic migrations through `c3d4e5f6a7b9` (`a1b2c3d4e5f7` generic platform, `b2c3d4e5f6a8` autonomous runtime, `c3d4e5f6a7b9` Agent Studio).
  - Consistent `UUIDString` mapping for `VARCHAR(36)` `tenant_id` foreign keys matching legacy `tenants.id`.
  - Composite DB-level foreign keys preventing cross-tenant or cross-scope edges and anchors.
- **Easy Community Self-Hosting:** Additive `deploy/community/docker-compose.yml` (`postgres:16-alpine`, `redis:7-alpine`, `backend`, `frontend` Nginx proxy) with optional `--profile streaming` (`redpanda`) and `--profile neo4j`, `.dockerignore`, and `docs/OPEN_SOURCE_SELF_HOSTING.md`.
- **Preserved Optional SOC Modules:** Existing IAM, RBAC, tenant isolation, governed containment, SIEM, and `deploy/self-hosted/docker-compose.yml` remain intact.

## License
- **MIT License** (`Copyright (c) 2025 Sai Arjun Koyalkar`).

## Known Limitations Before Public Tag
- Live **PostgreSQL 16** and **Docker Compose** clean-start/restart validation must run in the new `platform-postgres-ci.yml` GitHub Actions workflow (locally verified on PostgreSQL 18.3 + SQLite only).
- `BackgroundExecutionManager` is single-replica in-process (distributed multi-replica coordination is planned for a future release).
- Vector embeddings / `pgvector` are not yet enabled; memory search uses keyword & tag overlap scoring (`match_mode: "keyword_and_tag"`).
- `Findings` (`/findings`) and generic `Approvals` (`/approvals`) remain demo-only pending dedicated generic backend tables.
