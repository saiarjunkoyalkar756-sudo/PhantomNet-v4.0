# PhantomNet — Release Notes Draft (`v0.1.0-alpha.1`)

> **Status:** Single-node self-hosted alpha (`feat/modern-agent-platform`). Not claimed as production-ready or horizontally scalable.

## Highlights
- **General-Purpose AI Agent Platform:** Redesigned React 19 + Vite workspace with Dark & Light themes, Overview, AI Workspace, New Task, Tasks & Sessions, Task Detail (8 tabs with live SSE tailing), Agent Studio (My Agents, Templates, Playground, Conversations), Workflow Builder (React Flow), Dual Graph Explorer (D3 Context Graph + Execution Graph + Provenance Anchors), Knowledge & Memory (keyword & tag search), Tools UI, Model Providers status, and Activity & Logs.
- **Persistent Autonomous Runtime:** 10-state task lifecycle machine, sequential checkpoints, pinned `agent_snapshot` configuration per task, atomic DB-backed worker leases (`UPDATE ... WHERE status='pending'`), retries with exponential backoff, cooperative cancellation, expired-lease recovery, tracked `BackgroundExecutionManager` (`202 Accepted`), human-in-the-loop pause/respond/resume, and append-only `execution_events` enforced by ORM guards + PostgreSQL `BEFORE UPDATE OR DELETE` trigger.
- **PostgreSQL-First Storage (Neo4j Optional):**
  - Linear Alembic migrations through `d4e5f6a7b8c0` (`a1b2c3d4e5f7` generic platform, `b2c3d4e5f6a8` autonomous runtime, `c3d4e5f6a7b9` Agent Studio, `d4e5f6a7b8c0` gateway auth tables, `tenants.is_active`, and default tenant seed).
  - Consistent `UUIDString` mapping for `VARCHAR(36)` `tenant_id` foreign keys across `Tenant`, `User`, and all generic platform tables.
  - Composite DB-level foreign keys preventing cross-tenant or cross-scope edges and anchors.
- **Secure First-Admin Bootstrap:** Fail-closed `POST /api/auth/bootstrap-admin` (disabled unless `PHANTOMNET_BOOTSTRAP_TOKEN` is set to 16+ chars, constant-time header verification, PostgreSQL transaction advisory lock preventing concurrent duplicate admins, one-time check ensuring zero existing admins). Public `POST /api/auth/register` always assigns `role="user"`.
- **Easy Community Self-Hosting:** `deploy/community/docker-compose.yml` (`postgres:16-alpine`, `redis:7-alpine`, one-shot `migrate` service sharing `phantomnet-community-backend:local` with `backend`, and `frontend` Nginx proxy), pinned `alembic==1.13.1`, `dashboard_frontend/.dockerignore`, and optional `--profile streaming` (`redpanda`) and `--profile neo4j`.
- **Preserved Optional SOC Modules:** Existing IAM, RBAC, tenant isolation, governed containment, SIEM, and `deploy/self-hosted/docker-compose.yml` remain intact.

## License
- **MIT License** (`Copyright (c) 2025 Sai Arjun Koyalkar`).

## Known Alpha Limitations
- **Single-node deployment** with an in-process single-replica `BackgroundExecutionManager` (horizontal multi-replica coordination is not yet built).
- **Keyword/tag memory retrieval only** (`match_mode: "keyword_and_tag"`; `pgvector` semantic search is deferred).
- **Demo-only views:** `Findings` (`/findings`), generic `Approvals` (`/approvals`), and the `Overview` trend chart use clearly separated demo fixtures.
- **Deferred optional SOC tables:** 18 legacy/optional SOC-only tables not required for auth or the generic AI agent platform are not created by `d4e5f6a7b8c0`.
- **Role escalation:** Self-registered accounts (`role="user"`) have no platform write capabilities by default; operators use `POST /api/auth/bootstrap-admin` for the initial administrator.
