# PhantomNet Phase AQ-2 — Secret Consumer Inventory (Names Only)

> **Security Notice:** Contains secret names, consumers, and required/optional posture **only**. Zero secret values included.

| Secret Name | Consumers (File:Line) | Required / Optional | Provider Requirement |
| --- | --- | --- | --- |
| `JWT_SECRET_KEY` | `backend_api/gateway_service/main.py:79`, `backend_api/iam_service/auth_methods.py:78`, `backend_api/shared/secret_manager.py:11` | **Required** in `production`/`staging` (>=32 chars) | Env, File, or KMS/Vault |
| `DB_PASSWORD` | `backend_api/gateway_service/main.py:80`, `backend_api/shared/secret_manager.py:11` | **Required** in `production`/`staging` (>=8 chars) | Env, File, or KMS/Vault |
| `NEO4J_PASSWORD` | `backend_api/gateway_service/main.py:73`, `backend_api/shared/secret_manager.py:11` | **Conditional** (required only when `PHANTOMNET_GRAPH_BACKEND=neo4j`; currently unconditional in `CRITICAL_SECRET_KEYS`) | Env, File, or KMS/Vault |
| `PHANTOMNET_BOOTSTRAP_TOKEN` | First-admin bootstrap route (`POST /api/auth/bootstrap-admin`) | **Optional** (disabled when unset; one-time operator setup only) | Env or File (remove after bootstrap) |
| `REDIS_URL` | `backend_api/gateway_service/main.py` (`gateway_startup`) | **Optional** (falls back to `process_local_fallback` when unset) | Env or File (may contain auth; never log) |
| `DATABASE_URL` | `backend_api/shared/database.py`, `backend_api/alembic/env.py` | **Required** (PostgreSQL primary DB; never log credentials) | Env or File |
| LLM Provider API Keys (`OPENAI_API_KEY`, `GEMINI_API_KEY`, etc.) | `backend_api/gateway_service/provider_pool.py`, `llm_client.py` | **Optional** (deterministic fallback when unconfigured) | Env, File, or KMS/Vault |
