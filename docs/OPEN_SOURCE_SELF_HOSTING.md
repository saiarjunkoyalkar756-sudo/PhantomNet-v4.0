# PhantomNet Community Edition — Self-Hosting & Developer Guide

> **Scope & Honesty Notice:** This guide covers the modernized PhantomNet AI Agent Platform (generic agent sessions, tasks, steps, state, memory, append-only events, interactive React Flow & D3 graphs) alongside optional SOC modules.
>
> **Verification note:** On this development host, the migration and ORM suite was verified against **PostgreSQL 18.3** and isolated SQLite. Docker Engine and PostgreSQL 16 were not available locally during Milestone 5, so please validate `deploy/community/docker-compose.yml` on your Docker/Linux host before production use.

---

## 1. Architecture Overview

- **Default Generic Platform Stack (`deploy/community/docker-compose.yml`):**
  - **PostgreSQL** (`postgres:16-alpine`) — primary database for `agent_sessions`, `task_sessions`, `task_steps`, `agent_states`, `graph_nodes`, `graph_edges`, `execution_events` (append-only trigger on PostgreSQL), and `memory_records`.
  - **Redis** (`redis:7-alpine`) — rate limiting and replay/nonce caching.
  - **Backend API** (`backend_api/gateway_service/Dockerfile`) — FastAPI unified control plane (`/api/auth/*`, `/api/platform/*`, plus optional SOC routes).
  - **Frontend** (`dashboard_frontend/Dockerfile`) — React 19 + Vite production bundle served by Nginx with `/api/` and `/ws/` proxied to the backend.
- **Optional Profiles:**
  - `--profile streaming` adds **Redpanda** (Kafka-compatible broker used by legacy telemetry/agent-command workers).
  - `--profile neo4j` adds **Neo4j 5 Community** (optional compatibility backend when `PHANTOMNET_GRAPH_BACKEND=neo4j`).
- **Security Reference Stack:** The existing hardened Phase 7 deployment manifest remains untouched at `deploy/self-hosted/docker-compose.yml`.

---

## 2. Quick Start (Docker Compose)

### Windows (PowerShell)
```powershell
git clone https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0.git
cd PhantomNet-v4.0
Copy-Item deploy\community\.env.example deploy\community\.env
# Edit deploy\community\.env and set strong passwords & JWT_SECRET_KEY
docker compose -f deploy/community/docker-compose.yml --env-file deploy/community/.env up -d --build
```

### Linux / macOS
```bash
git clone https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0.git
cd PhantomNet-v4.0
cp deploy/community/.env.example deploy/community/.env
# Edit deploy/community/.env and set strong passwords & JWT_SECRET_KEY
docker compose -f deploy/community/docker-compose.yml --env-file deploy/community/.env up -d --build
```

Run database migrations after PostgreSQL is healthy:
```bash
docker compose -f deploy/community/docker-compose.yml exec backend alembic -c /app/backend_api/alembic.ini upgrade head
```

Open **http://localhost:3000** in your browser.
- To explore the UI immediately without configuring an AI provider or backend account, click **Explore Demo Workspace** on the sign-in screen (uses clearly labeled local mock data).
- For persistent live data, register an account via the sign-up flow or `/api/auth/register`.

---

## 3. Local Development (Without Docker)

### Frontend
```powershell
cd dashboard_frontend
npm ci
npm run dev
```
Open **http://localhost:5173** and click **Explore Demo Workspace** for mock-data mode.

### Backend Tests
```powershell
python -m pytest -v tests/test_platform_api.py tests/test_postgres_agent_platform_schema.py tests/test_autonomous_defense_migration.py tests/test_dashboard_soc_console_contract.py
```

---

## 4. Environment Variable Reference

| Variable | Required | Default | Purpose |
| :--- | :---: | :--- | :--- |
| `POSTGRES_DB` | Yes | `phantomnet` | PostgreSQL database name |
| `POSTGRES_USER` | Yes | `phantomnet` | PostgreSQL user |
| `POSTGRES_PASSWORD` | Yes | — | PostgreSQL password (no default) |
| `REDIS_PASSWORD` | Yes | — | Redis password (no default) |
| `JWT_SECRET_KEY` | Yes | — | 32+ char secret for signing JWTs |
| `PHANTOMNET_WEB_PORT` | No | `3000` | Loopback host port for frontend |
| `PHANTOMNET_API_PORT` | No | `8001` | Loopback host port for backend API |
| `PHANTOMNET_GRAPH_BACKEND` | No | `postgres` | `postgres` \| `memory` \| `neo4j` |
| `PHANTOMNET_AI_PROVIDER` | No | empty | `gemini` \| `openai` \| `ollama` |
| `PHANTOMNET_AI_MODEL` | No | provider default | Model name override |
| `PHANTOMNET_AI_API_KEY` | No | empty | API key for `gemini` or `openai` |
| `PHANTOMNET_OLLAMA_URL` | No | `http://host.docker.internal:11434` | Local Ollama endpoint |
| `NEO4J_PASSWORD` | Only with `--profile neo4j` | empty | Neo4j auth password |

---

## 5. Supported AI Providers

Only providers implemented in `backend_api/gateway_service/llm_client.py` are supported:
- **Google Gemini** (`PHANTOMNET_AI_PROVIDER=gemini`, default `gemini-2.5-flash`)
- **OpenAI** (`PHANTOMNET_AI_PROVIDER=openai`, default `gpt-4o-mini`)
- **Ollama (Local)** (`PHANTOMNET_AI_PROVIDER=ollama`, default `llama3.2`)

Leave `PHANTOMNET_AI_PROVIDER` empty to run the platform without external LLM calls.

---

## 6. Resource Requirements & Operations

- **Minimum (community stack):** 2 vCPU, 2 GB RAM, 10 GB disk.
- **With `--profile streaming` or `--profile neo4j`:** 4 vCPU, 4+ GB RAM recommended.
- **Backup PostgreSQL:**
  ```bash
  docker compose -f deploy/community/docker-compose.yml exec -T postgres pg_dump -U phantomnet phantomnet > backup.sql
  ```
- **Restore PostgreSQL:**
  ```bash
  cat backup.sql | docker compose -f deploy/community/docker-compose.yml exec -T postgres psql -U phantomnet -d phantomnet
  ```
- **Upgrade:** Pull latest code, rebuild images (`docker compose ... up -d --build`), and run `alembic upgrade head`.

---

## 7. Known Limitations
- Full Docker Compose clean-start & restart verification has not yet been executed on this Windows host (Docker Engine not installed locally).
- Database migration `a1b2c3d4e5f7` was verified against **PostgreSQL 18.3** and SQLite; verify against **PostgreSQL 16** in Linux CI.
- `Agent Management`, `Findings`, `Approvals`, and `Model Providers` UI views currently use local demo fixtures where generic backend tables are not yet exposed.
- Existing `backend_api/gateway_service/main.py` still calls `get_secret("NEO4J_PASSWORD")` on startup when `ENVIRONMENT=production`; in community `development` mode it generates an ephemeral placeholder safely.
