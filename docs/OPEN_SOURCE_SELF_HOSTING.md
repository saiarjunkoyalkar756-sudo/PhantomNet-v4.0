# PhantomNet Community Edition — Self-Hosting & Developer Guide

> **Scope & Status (`v0.1.0-alpha.1`):** PhantomNet is an open-source, self-hosted, single-node AI agent platform (persistent agent definitions & versions, conversations, tasks, checkpoints, append-only execution events, keyword/tag memory, tool registry, and interactive React Flow & D3 graphs). Existing SOC / cybersecurity modules remain optional and separate from the generic agent engine.
>
> **Verification note:** Verified against a clean **PostgreSQL 16** + **Redis 7** Docker Compose stack (WSL2 Ubuntu, Docker 29.1.3 / Compose v5.1.4) reaching Alembic head `d4e5f6a7b8c0`, including auth registration, login, Redis rate limiting, RBAC, agent/conversation/memory/task execution, SSE streaming, dual graph API, checkpoints, and container restart persistence.

---

## 1. Architecture Overview

- **Default Generic Platform Stack (`deploy/community/docker-compose.yml`):**
  - **PostgreSQL 16** (`postgres:16-alpine`) — primary database for auth, tenants, `agent_sessions`, `task_sessions`, `task_steps`, `agent_states`, `agent_definitions`, `agent_versions`, `agent_conversations`, `agent_messages`, `graph_nodes`, `graph_edges`, `execution_events` (append-only trigger on PostgreSQL), and `memory_records`.
  - **Redis 7** (`redis:7-alpine`) — auth rate limiting (`5/min` on `/api/auth/token`) and replay/nonce caching.
  - **One-shot `migrate` service** — shares the backend image (`phantomnet-community-backend:local`), waits for PostgreSQL health, runs `alembic -c /app/backend_api/alembic.ini upgrade head`, and exits `0` before `backend` starts.
  - **Backend API** (`backend_api/gateway_service/Dockerfile`) — FastAPI control plane (`/api/auth/*`, `/api/platform/*`, plus optional SOC routes). Waits for PostgreSQL healthy, Redis healthy, and `migrate` completed successfully.
  - **Frontend** (`dashboard_frontend/Dockerfile`) — React 19 + Vite production bundle served by Nginx. Waits for `backend` healthy.
- **Optional Profiles (not required for the generic AI agent platform):**
  - `--profile streaming` adds **Redpanda** (Kafka-compatible broker used by legacy SOC telemetry / agent-command workers).
  - `--profile neo4j` adds **Neo4j 5 Community** (optional compatibility graph backend when `PHANTOMNET_GRAPH_BACKEND=neo4j`).
- **Hardened Reference Stack:** `deploy/self-hosted/docker-compose.yml` remains separate and unchanged.

---

## 2. Quick Start (Docker Compose)

### Windows (PowerShell)
```powershell
git clone https://github.com/saiarjunkoyalkar756-sudo/Phantomnet.git
cd Phantomnet
Copy-Item deploy\community\.env.example deploy\community\.env
# Edit deploy\community\.env: set strong POSTGRES_PASSWORD, REDIS_PASSWORD, JWT_SECRET_KEY (32+ chars)
# Optionally set PHANTOMNET_BOOTSTRAP_TOKEN (16+ random chars) to create your first admin account
docker compose -f deploy/community/docker-compose.yml --env-file deploy/community/.env up -d --build
```

### Linux / macOS
```bash
git clone https://github.com/saiarjunkoyalkar756-sudo/Phantomnet.git
cd Phantomnet
cp deploy/community/.env.example deploy/community/.env
# Edit deploy/community/.env: set strong POSTGRES_PASSWORD, REDIS_PASSWORD, JWT_SECRET_KEY (32+ chars)
# Optionally set PHANTOMNET_BOOTSTRAP_TOKEN (16+ random chars) to create your first admin account
docker compose -f deploy/community/docker-compose.yml --env-file deploy/community/.env up -d --build
```

The `migrate` service runs automatically on startup. Check service status:
```bash
docker compose -f deploy/community/docker-compose.yml --env-file deploy/community/.env ps -a
```

Open **http://localhost:3000** (or click **Explore Demo Workspace** on the sign-in screen to preview UI fixtures without configuring a backend account or AI provider).

---

## 3. First-Administrator Bootstrap & Registration

- **Normal public registration (`POST /api/auth/register`)** always assigns `role="user"` and never grants admin or write privileges automatically.
- **Initial administrator setup (`POST /api/auth/bootstrap-admin`)** is fail-closed:
  1. Set `PHANTOMNET_BOOTSTRAP_TOKEN` (16+ random characters) in `deploy/community/.env` and start/restart `backend`.
  2. Call `POST /api/auth/bootstrap-admin` once with the `X-Bootstrap-Token` header:
     ```bash
     curl -X POST http://127.0.0.1:8001/api/auth/bootstrap-admin \
       -H "Content-Type: application/json" \
       -H "X-Bootstrap-Token: $PHANTOMNET_BOOTSTRAP_TOKEN" \
       -d '{"username":"admin","password":"<strong-password>"}'
     ```
  3. **Remove `PHANTOMNET_BOOTSTRAP_TOKEN`** from `deploy/community/.env` and restart `backend` (`docker compose ... restart backend`).
- Bootstrap refuses requests (`403`) if `PHANTOMNET_BOOTSTRAP_TOKEN` is unset/short or the header does not match (constant-time comparison). Once any `admin` user exists, subsequent bootstrap calls return `409`.

---

## 4. Environment Variable Reference

| Variable | Required | Default | Purpose |
| :--- | :---: | :--- | :--- |
| `POSTGRES_DB` | Yes | `phantomnet` | PostgreSQL database name |
| `POSTGRES_USER` | Yes | `phantomnet` | PostgreSQL user |
| `POSTGRES_PASSWORD` | Yes | — | PostgreSQL password (no default) |
| `REDIS_PASSWORD` | Yes | — | Redis password (no default) |
| `JWT_SECRET_KEY` | Yes | — | 32+ char secret for signing JWTs |
| `PHANTOMNET_BOOTSTRAP_TOKEN` | No | empty | One-time 16+ char token enabling `POST /api/auth/bootstrap-admin` when no admin exists |
| `PHANTOMNET_WEB_PORT` | No | `3000` | Loopback host port for frontend |
| `PHANTOMNET_API_PORT` | No | `8001` | Loopback host port for backend API |
| `PHANTOMNET_GRAPH_BACKEND` | No | `postgres` | `postgres` (default durable) \| `memory` (ephemeral) \| `neo4j` (optional) |
| `PHANTOMNET_AI_PROVIDER` | No | empty | `gemini` \| `openai` \| `ollama` |
| `PHANTOMNET_AI_MODEL` | No | provider default | Model name override |
| `PHANTOMNET_AI_API_KEY` | No | empty | API key for `gemini` or `openai` |
| `PHANTOMNET_OLLAMA_URL` | No | `http://host.docker.internal:11434` | Local Ollama endpoint |
| `NEO4J_PASSWORD` | Only with `--profile neo4j` | empty | Neo4j password (required only when `PHANTOMNET_GRAPH_BACKEND=neo4j`) |

---

## 5. Supported AI Providers

Implemented in `backend_api/gateway_service/llm_client.py`:
- **Google Gemini** (`PHANTOMNET_AI_PROVIDER=gemini`, default `gemini-2.5-flash`)
- **OpenAI** (`PHANTOMNET_AI_PROVIDER=openai`, default `gpt-4o-mini`)
- **Ollama (Local)** (`PHANTOMNET_AI_PROVIDER=ollama`, default `llama3.2`)

Leave `PHANTOMNET_AI_PROVIDER` empty to run with the deterministic planner fallback and no external LLM calls.

---

## 6. Operations (Backup, Restore, Upgrade)

- **Minimum resources:** 2 vCPU, 2 GB RAM, 10 GB disk (4 vCPU / 4+ GB RAM with optional `--profile streaming` or `--profile neo4j`).
- **Backup PostgreSQL:**
  ```bash
  docker compose -f deploy/community/docker-compose.yml exec -T postgres pg_dump -U phantomnet phantomnet > backup.sql
  ```
- **Restore PostgreSQL:**
  ```bash
  cat backup.sql | docker compose -f deploy/community/docker-compose.yml exec -T postgres psql -U phantomnet -d phantomnet
  ```
- **Upgrade:** Pull latest code and run `docker compose -f deploy/community/docker-compose.yml --env-file deploy/community/.env up -d --build` (the `migrate` service applies any new Alembic migrations before `backend` starts).

---

## 7. Known Alpha Limitations (`v0.1.0-alpha.1`)
- Single-node / single-replica in-process `BackgroundExecutionManager` (not distributed across multiple replicas).
- Memory search uses keyword/tag matching in PostgreSQL (no `pgvector` semantic embeddings yet).
- `/findings`, generic `/approvals`, and the `Overview` trend chart still use clearly separated demo fixtures.
- Self-registered accounts (`role="user"`) have no platform write capabilities by default; use `POST /api/auth/bootstrap-admin` for the initial administrator.
- Optional legacy SOC tables (18 tables not used by auth or the generic AI agent platform) are not created by the minimal community auth migration `d4e5f6a7b8c0`.
