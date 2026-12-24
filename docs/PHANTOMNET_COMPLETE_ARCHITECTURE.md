# PhantomNet Complete Architecture

## Overview
PhantomNet is an open-source (MIT), self-hosted, general-purpose autonomous AI agent platform with a strictly **simulation-only** defensive governance workspace.

## Core Layers
1. **API & Auth Gateway (`backend_api/gateway_service/`):** FastAPI with JWT auth, RBAC capability enforcement (`alerts:read`, `cases:write`), tenant scoping, correlation ID middleware, unified `/metrics`, and optional-dependency-aware `/ready`.
2. **Persistence (`backend_api/shared/database.py`):** PostgreSQL 16 primary database, Alembic single head (`a7b8c9d0e1f2`), Redis 7 optional cache/coordination. Zero schema migrations added across Phases I1–AF.
3. **Autonomous Runtime (`backend_api/runtime/`):**
   - `planner.py`, `engine.py`, `worker.py`, `durable_worker.py`, `dag_executor.py`, `observability.py`
   - Provider failover pool with circuit breaker (`provider_pool.py`)
   - **Phase W:** `multi_agent.py` (11 specialized roles, bounded cycle-free delegation, structured scrubbed messaging)
   - **Phase X:** `investigation.py` (structured facts vs hypotheses, uncertainty, evidence refs, audit timeline)
   - **Phase Y:** `knowledge_service.py` + `memory_service.py` (9 epistemic types, versioning/supersession, contradiction detection, role-scoped retrieval, `<untrusted_memory_data>` wrapper)
   - **Phase AB:** `recovery_service.py` (simulation-only recovery plans, human approval gate, mandatory verification evidence)
   - **Phase AC:** `autonomous_dispatch.py` (idempotent batch dispatch, `at_least_once_idempotent` semantics, durable `WorkerLeaseRow` visibility, parent-result aggregation)
   - **Phase AH/AJ:** `shared_state.py` wired into `RuntimeMetrics` (`observability.py`) and `ProviderFailoverPool` (`provider_pool.py`) for optional Redis multi-process metrics & circuit breaker sharing with TTLs and graceful `process_local_fallback`.
4. **Governance & Evaluation (`backend_api/governance/`):**
   - Synthetic scenario orchestrator (`scenario_service.py`), simulation ledger (`simulator.py`), evaluation framework (`evaluation.py`), versioned integration contracts (`integration_contracts.py` enforcing `enforcement_enabled=False`).
5. **Frontend (`dashboard_frontend/src/`):** React 19 + Vite 7 + Tailwind CSS + Lucide React 1.x + React Flow + D3 across `/overview`, `/workspace`, `/tasks`, `/agent-management`, `/multi-agent`, `/workflows`, `/traffic-intelligence`, `/evidence`, `/investigations`, `/exploration-graph`, `/memory`, `/findings`, `/decisions`, `/defence-readiness`, `/evaluations`, `/approvals`, `/providers`, `/tools`, `/activity`, and `/settings`.
