# PhantomNet — Whole-Project Audit

**Date:** 2026-12-25  
**Repository:** `PhantomNet-v4.0`  
**Branch:** `feat/platform-v0.2-polish`  
**Local Committed HEAD:** `b3ceb32aa18043528227ce418a7a08f722e31cc8` (+ uncommitted local AQ-1/2/3/4 and session fixes)  
**Baseline Tag:** `v0.1.0-alpha.1` (untouched)

## Inventory (Measured Directly)
- **Backend modules (`backend_api/`):** `76` directories (`runtime/`: `24` files, `governance/`: `9` files, `traffic_intel/`: `5` files)
- **Alembic migration head:** Single head **`a7b8c9d0e1f2 (head)`**
- **Frontend pages (`dashboard_frontend/src/pages/`):** `57` JSX page components
- **Backend test files (`tests/test_*.py`):** `211` files
- **Docs (`docs/`):** `26+` PhantomNet architecture, audit, and acceptance reports

## Key Architectural Findings
1. **Primary Database:** PostgreSQL 16 (`asyncpg` + SQLAlchemy 2.0). Redis 7 is optional for shared `RuntimeMetrics`, `ProviderFailoverPool`, and SlowAPI rate limiting. Neo4j and Redpanda/Kafka are optional profiles.
2. **Core Platform vs. Legacy/Retired Modules:** Active platform runs through `backend_api/gateway_service/` (`main.py`, `platform_routes.py`, `traffic_intel_routes.py`, `provider_config_store.py`, `llm_client.py`), `backend_api/runtime/`, `backend_api/governance/`, `backend_api/traffic_intel/`, `backend_api/evidence_explorer/`, and `backend_api/iam_service/`.
3. **Simulation-Only Boundary:** All active-response adapters (`endpoint_containment`, `aws_security_group_containment`, `wazuh_active_response`, `telemetry_replication`) default to **disabled** (`enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`).
4. **Key Bugs Closed in This Programme:**
   - Unconditional `<DemoNotice />` removed from 5 authenticated pages.
   - Write-only Fernet-encrypted LLM provider API key vault (`provider_config_store.py`) + `openai_compatible` gateway support + `ModelProvidersPage.jsx` UI + `complete_chat` fix.
   - `/api/alerts` missing-table HTTP `500` handled gracefully; `/knowledge` redirects to `/memory`.
   - **12-file double-unwrap bug** (`res?.data?.data ?? res?.data ?? {}` → `?? res ?? {}`) fixed across Traffic Intelligence, Multi-Agent, Investigations, Evidence Explorer, Decisions, Defence Readiness, Evaluations, Recovery, Workers, Knowledge, Workflow Builder, and `StructuredKnowledgePanel`.
   - HTTP `429` false-logout fixed (`api.js` status propagation + `authStore.js` clears session only on `401`/`403`; `RATE_LIMIT_THRESHOLD` / `RATE_LIMIT_WINDOW` env-configurable with `Retry-After`).
   - Unified 13-stage **AI Defence Engine** (`ai_defence_engine.py`, `GET/POST /api/platform/defence-engine/*`, `AIDefenceEnginePanel.jsx`).
