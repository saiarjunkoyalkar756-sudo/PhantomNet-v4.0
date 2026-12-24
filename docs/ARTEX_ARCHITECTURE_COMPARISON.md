# PhantomNet vs. ARTEX — Architecture Comparison & Evolution Plan

> **Scope & Status:** Read-only architectural assessment and target-architecture proposal.
> **Non-operational boundary:** No application code, database migrations, dependencies, or live network/security-enforcement integrations were modified for this document.
> **License boundary:** ARTEX is licensed under **AGPL-3.0**; PhantomNet is licensed under **MIT**. ARTEX is studied strictly as an architectural reference — **no ARTEX source code, assets, credentials, or branding may be copied into PhantomNet**.

---

## 1. Repository Structures & Isolation

| Attribute | PhantomNet (Product) | ARTEX (Reference Only) |
| --- | --- | --- |
| **Local path** | `C:\Users\koyal\Downloads\phantomnet\PhantomNet-v4.0` | `C:\Users\koyal\Downloads\phantomnet\ARTEX` |
| **Branch** | `feat/platform-v0.2-polish` | `main` |
| **HEAD SHA** | `0a983497dcddeecdde1043dee1666de494aa59a9` (+ uncommitted v0.2 work) | `40936f8f6fa2d5b786fd9eb77928e7298fe20d59` |
| **Remotes** | `phantomnet` (`Phantomnet.git`), `origin` (`PhantomNet-v4.0.git`, legacy) | `origin` (`https://github.com/BaaRai/ARTEX.git`) |
| **Working tree** | Active v0.2 polish (uncommitted) | Clean |
| **License** | MIT (`LICENSE`) | GNU AGPL-3.0 (`LICENSE`) |
| **Primary stack** | Python 3.11+ / FastAPI / SQLAlchemy / Alembic + React 19 / Vite + PostgreSQL 16 + Redis 7 | Go (`go.mod`) + embedded Next.js 16 / React 19 UI + PostgreSQL (49 SQL migrations) |

Both repositories remain strictly separate directories with independent Git histories and remotes.

### High-level directory comparison

- **PhantomNet:** `backend_api/` (`runtime/`, `gateway_service/`, `iam_service/`, `shared/`, `alembic/`), `dashboard_frontend/` (`src/pages/`, `src/features/`, `src/services/`, `src/store/`, `src/router/`), `deploy/community/`, `docs/`, `tests/`, plus optional legacy SOC directories (`blockchain_layer/`, `phantomnet_agent/`, `integrations/`).
- **ARTEX:** `cmd/` (14 CLI/service binaries including `cmd/artex`, `artex-runner`, `artex-egress-proxy`, `artex-mcp-server`), `agent/`, `db/migrations/` (49 files), `server/`, `traffic/`, `evidence/`, `intercept/`, `guard/`, `egress/`, `llmpool/`, `llmrec/`, `mcphttp/`, `notify/`, `report/`, `sidequestion/`, `skills/`, `web/src/app/`.

---

## 2. ARTEX Architecture Overview

From `README.md` and `docs/ARCHITECTURE.md`:

- **Core loop:** Event-driven closed loop (`goals` → `planner` → frontier intent queue → concurrent `worker` goroutines → write-back to dual graphs → graph-change debounce wakes planner). Quiet mode suppresses redundant planning when the open-goal fingerprint has not changed.
- **Dual-graph model (PostgreSQL):**
  - *Asset graph* (shared across tasks): `companies`, `company_scope`, `assets`, `task_scope`.
  - *Exploration graph* (per-task): `explorations`, `exploration_nodes`, `activity`, `intent_*`, `coverage_*`.
  - Linked via anchors (`exploration_anchors` / `finding_assets`) tying findings and exploration steps to concrete entities.
- **Traffic & evidence:** Dedicated recording MITM proxy (`traffic/`) and separate evidence archive (`evidence/`). Retention pruning deletes expired raw traffic while preserving bound evidence snapshots.
- **Governance & trust boundaries:**
  - `PreToolUse` approval hook (`intercept/` + `guard/`) with argv-prefix rules, scope gates, risk scoring, and dial-time DNS pinning (`PinnedDialer`, `RedirectCheck`).
  - Nonce-tagged untrusted tool-output boundary framing (`agent/untrusted_boundary.go`).
  - AES-256-GCM secret sealing with per-column AAD (`db/secrets.go`).
  - `egress/` per-host noise governor (token bucket, jitter, backoff).
- **Provider & extensibility:** `llmpool` (ordered failover + multi-LLM worker rotation), `llmrec` (raw wire capture), `mcphttp` (MCP HTTP/SSE transport), `sidequestion` (mid-run human Q&A suspending only the active intent), `skills/` (`SKILL.md` directories), `notify/` (masked outbound channels).
- **Deployment:** Single Go binary embedding the Next.js UI + PostgreSQL + runner/worker container orchestration (`docker-compose.yml` + overlay files for Desktop, egress, sandbox, Ghidra, JEPA, SELinux).

### What translates well to PhantomNet vs. what is ARTEX-specific

| Transferable architectural patterns | ARTEX-specific (do not replicate in PhantomNet) |
| --- | --- |
| Dual-graph separation (shared Context vs. per-task Execution) linked by anchors | Offensive penetration-testing skills (`nuclei-scan`, `edr-bypass-re`, `bbot-recon`, etc.) |
| Closed-loop planner → intent frontier → worker write-back | MITM interception proxy, browser capture extension, and target tamper hooks |
| Evidence-bound findings surviving raw-event retention pruning | Live exploit execution, sandboxed Kali/Bash runner containers, Android/Ghidra tooling |
| Nonce-framed untrusted-output boundaries and human-in-the-loop mid-run Q&A | Target noise governor / egress proxy against external hosts |
| Per-column AEAD secret sealing and redacted startup configuration | Go binary embedding Next.js UI (PhantomNet already has FastAPI + Vite/Nginx) |
| Multi-provider failover and transparent rotation policies | AGPL-3.0 source code, assets, and offensive prompt/skill templates |

---

## 3. PhantomNet Current Architecture (Source-Verified Audit)

| Capability | Status | Evidence in repository |
| --- | --- | --- |
| **Autonomous planner & worker engine** | **Implemented and verified** | `backend_api/runtime/engine.py`, `planner.py`, `worker.py`, `lifecycle.py`, `manager.py`. Closed loop with budgets, checkpoints, retries, cooperative cancellation, and `plan_source` transparency (`llm`, `deterministic_fallback`, `reconcile`). |
| **Background execution & recovery** | **Implemented but incomplete** | `backend_api/runtime/scheduler.py` (`BackgroundExecutionManager`): duplicate-run guard, semaphore concurrency, expired-lease recovery, graceful shutdown. **Gap:** single-replica, in-process only (not multi-node distributed). |
| **Persistent agent sessions & Studio** | **Implemented and verified** | `studio_routes.py`, `AgentManagementPage.jsx`: agent definitions, version snapshots, templates, conversations, message pagination, idempotency (`client_message_id`), retry, and pinned `agent_snapshot` in tasks. |
| **Task lifecycle & checkpoints** | **Implemented and verified** | `manager.py`, `TaskDetailPage.jsx`, `TasksSessionsPage.jsx`: persistent task transitions, numbered `TaskCheckpointRow` snapshots, SSE replay (`Last-Event-ID`). |
| **Memory service** | **Implemented and verified** | `memory_service.py`, `platform_routes.py` (`POST`/`GET`/`PATCH`/`DELETE`/`search` with route-order fix): tenant-scoped CRUD + keyword/tag scoring (`match_mode: "keyword_and_tag"`). **Gap:** no vector/semantic search (explicitly labeled as keyword/tag). |
| **Context & execution dual graphs** | **Implemented and verified** | `graph_sync.py`, `PostgresTenantGraphStore`, `ExplorationGraphPage.jsx`: PostgreSQL-backed `context` and `execution` scopes with `GraphAnchorRow`, composite tenant/scope FKs, and accessible Graph/List table view. |
| **Visual Workflow Builder** | **Implemented but incomplete** | `WorkflowBuilderPage.jsx`, `workflowValidation.js`: React Flow DAG editor with Kahn cycle validation and persistence. **Gap:** persisted DAG layouts are not directly executed node-by-node by the autonomous runtime yet. |
| **Event history & SSE** | **Implemented and verified** | `ExecutionEventRepository`, PostgreSQL append-only trigger (`execution_events`), `/api/platform/events`, `/api/platform/tasks/{id}/events/stream`. |
| **Provider abstraction** | **Implemented and verified** | `llm_client.py`: Gemini, OpenAI, and Ollama support, `configuration_status()`, real `usage` extraction, normalized error codes (`missing_api_key`, `invalid_credentials`, `rate_limited`, `model_unavailable`, `provider_error`), secret scrubbing. **Gap:** no multi-profile failover/rotation pool yet. |
| **Tool registry** | **Implemented and verified** | `tool_registry.py`, `ToolsPage.jsx`: Pydantic-validated harmless productivity tools (`text.stats`, `extract_bullets`, `format_report`) with capability checks, timeouts, and `ToolExecutionRow` audit records. |
| **Human interaction & approvals** | **Partially implemented** | `interactions.py`, `TaskDetailPage.jsx`: task-scoped clarification/approval pause-and-resume works. Global `ApprovalsPage.jsx` and `FindingsPage.jsx` are intentionally honest deferred views in authenticated mode. |
| **Traffic intelligence (non-operational)** | **Missing** | No synthetic traffic ingestion, normalization pipeline, or timeline correlation module for the generic community platform (legacy SOC pages exist separately and require optional backend services). |
| **Decision governance & simulated outcomes** | **Partially implemented** | Legacy SOC `governed-response` and `SOARPage.jsx` exist as optional modules. Generic platform lacks a unified policy representation, confidence/uncertainty model, and simulated-outcome ledger. |
| **Multi-tenant isolation & RBAC** | **Implemented and verified** | `require_capability(...)`, strict `tenant_id` filtering, `extra="forbid"` request schemas, fail-closed `POST /api/auth/bootstrap-admin` with `pg_advisory_xact_lock`, normal registration creates `role="user"`. |
| **PostgreSQL & Redis self-hosting** | **Implemented and verified** | `deploy/community/docker-compose.yml`: PostgreSQL 16, Redis 7, one-shot `migrate` service (`alembic==1.13.1`, head `d4e5f6a7b8c0`), FastAPI backend, Nginx-served React 19 frontend, optional `streaming` (Redpanda) and `neo4j` profiles. |

---

## 4. Side-by-Side Capability Comparison

| Dimension | ARTEX (Reference) | PhantomNet (Current v0.2) | Target Evolution |
| --- | --- | --- | --- |
| **Runtime language** | Go | Python (FastAPI, SQLAlchemy async) | Keep Python/FastAPI |
| **Primary DB** | PostgreSQL (49 SQL migrations) | PostgreSQL 16 (Alembic, head `d4e5f6a7b8c0`) | Keep PostgreSQL default; Neo4j/Redpanda optional |
| **Multi-agent loop** | Event-driven planner + N workers + quiet mode | Event-driven planner + WorkerPool + budgets | Add quiet-mode fingerprint & planner-to-workflow link |
| **Dual graphs** | Asset graph + Exploration graph + anchors | Context graph + Execution graph + `GraphAnchorRow` | Add timeline scrubbing & synthetic-event anchors |
| **Traffic & evidence** | Live MITM proxy + browser ext + evidence store | None in generic platform | **Non-operational synthetic** traffic & evidence prototype |
| **Approvals & governance** | `PreToolUse` hook, rules, approver audit | Per-task `HumanInteractionRow` | Unified policy/confidence/simulated-outcome layer |
| **Provider management** | Multi-profile pool, failover, rotation | Single active provider (`llm_client.py`) | Add optional multi-profile fallback chain |
| **UI** | Next.js 16 (embedded in Go binary) | React 19 + Vite + Nginx + React Flow + D3 | Unified original PhantomNet design system |
| **License** | AGPL-3.0 | MIT | Maintain strict MIT cleanliness |

---

## 5. Existing Reusable PhantomNet Components

Do **not** rebuild these; evolve them incrementally:
- `backend_api/runtime/`: `engine.py`, `planner.py`, `worker.py`, `manager.py`, `scheduler.py`, `lifecycle.py`, `graph_sync.py`, `memory_service.py`, `tool_registry.py`, `interactions.py`, `usage_service.py`.
- `backend_api/gateway_service/`: `platform_routes.py`, `studio_routes.py`, `llm_client.py`, `main.py` (health-skipping `blacklist_middleware`, conditional Neo4j loading, bootstrap admin).
- `backend_api/shared/`: `database.py` (ORM models, `UUIDString`), `execution_event_repository.py`, `PostgresTenantGraphStore`, `runtime_posture.py`.
- `dashboard_frontend/`: `OverviewPage.jsx`, `AIWorkspacePage.jsx`, `AgentManagementPage.jsx`, `TasksSessionsPage.jsx`, `TaskDetailPage.jsx`, `WorkflowBuilderPage.jsx`, `ExplorationGraphPage.jsx`, `KnowledgeMemoryPage.jsx`, `ToolsPage.jsx`, `ModelProvidersPage.jsx`, `ActivityLogsPage.jsx`, `authRedirect.js`, `workflowValidation.js`.
- `deploy/community/docker-compose.yml` & `.env.example`.

---

## 6. Key Architectural Gaps

1. **Single-replica execution manager:** `BackgroundExecutionManager` uses in-process `asyncio.Task` tracking (acceptable for single-node alpha; must be documented and later backed by durable queue/worker claims for multi-replica HA).
2. **Non-executable Workflow DAGs:** `WorkflowBuilderPage.jsx` persists validated DAGs, but the autonomous engine does not yet execute user-authored DAG nodes directly.
3. **Global Findings / Approvals / Evidence gap:** Per-task `HumanInteractionRow` works, but cross-task evidence exploration, global approval inbox, and policy-driven decision explanations are deferred.
4. **No non-operational traffic intelligence module:** No synthetic event ingestion, normalization schema, timeline correlation, or evidence-linked synthetic classifications exist for community users.
5. **Single-provider runtime:** `llm_client.py` supports Gemini, OpenAI, and Ollama, but lacks configurable failover chains or role-based model routing.
6. **Keyword-only memory:** No optional pluggable vector/semantic retrieval layer (keep keyword/tag honest as baseline).

---

## 7. Target Architecture Diagram

```mermaid
flowchart TB
  subgraph UI["E. Unified Dashboard (React 19 · Vite · React Flow · D3)"]
    OV["Overview & Health"]
    WS["AI Workspace & Agents"]
    TK["Tasks & Workflow DAGs"]
    TI["Traffic Intelligence (Synthetic)"]
    KG["Knowledge Graph & Evidence"]
    DG["Decisions & Approvals"]
    PR["Providers & Activity"]
  end

  subgraph API["FastAPI Gateway (Tenant-Scoped · RBAC · SSE)"]
    RT["Platform & Studio Routes"]
    TR["Synthetic Traffic API (Fixtures Only)"]
    EV["Evidence & Governance API"]
  end

  subgraph CORE["A. Autonomous Agent Core"]
    PL["Planner (LLM / Deterministic Fallback)"]
    WK["Worker Pool & Tool Registry"]
    SC["Execution Manager & Checkpoints"]
    MM["Memory Service (Keyword / Optional Vector)"]
    LP["Provider Abstraction (Failover Ready)"]
  end

  subgraph INTEL["B. Traffic Intelligence (Non-Operational)"]
    FX["Synthetic Event Fixtures"]
    NM["Event Normalizer & Correlator"]
  end

  subgraph GOV["D. Decision & Governance Layer"]
    PO["Policy Definitions"]
    EX["Decision Explanations & Confidence"]
    HI["Human Approval Workflow"]
    SO["Simulated Outcome Ledger"]
  end

  subgraph DATA["Persistence & Optional Services"]
    PG[("PostgreSQL 16 (Default Source of Truth)")]
    RD[("Redis 7 (Coordination & Rate Limits)")]
    OPT[("Optional: Neo4j / Redpanda")]
  end

  UI --> API
  RT --> CORE
  TR --> INTEL
  EV --> GOV
  CORE --> PG
  CORE --> RD
  INTEL --> PG
  GOV --> PG
  PG -. "C. Context + Execution Graphs + Anchors" .-> KG
  OPT -. "Optional profiles only" .- API
```

---

## 8. Proposed Module Boundaries

1. **A. Autonomous Agent Core (`backend_api/runtime/`):** Persistent agent identities, sessions, planner/worker coordination, checkpoints, recovery, bounded memory, provider abstraction, task observability.
2. **B. Traffic Intelligence Prototype (`backend_api/traffic_intel/`, future additive module):** Strictly synthetic fixture ingestion, normalization into a canonical event envelope, timeline correlation, explainable classifications, evidence pointers. **Zero** live packet capture, network interface binding, or external probing.
3. **C. Knowledge & Context Graph (`backend_api/runtime/graph_sync.py` + `PostgresTenantGraphStore`):** Entities, relationships, event-to-evidence anchors, task/agent lineage, timeline-filtered exploration, strict tenant/graph-scope isolation in PostgreSQL.
4. **D. Decision & Governance Layer (`backend_api/governance/`, future additive module):** Declarative policies, decision explanations with confidence/uncertainty scores, cross-task human approval inbox, immutable audit log, simulated action outcomes. **Zero** live blocking or automated enforcement.
5. **E. Unified Dashboard (`dashboard_frontend/src/`):** Original PhantomNet design system, responsive desktop/mobile, light/dark/system themes, React Flow + D3 with accessible list alternatives, explicit **Live Data vs. Synthetic Fixture** badges.

---

## 9. Database & Event-Model Recommendations

- Keep **PostgreSQL 16** as the sole mandatory database for community deployments; keep Neo4j and Redpanda behind optional Compose profiles.
- Reuse existing tables (`agent_definitions`, `agent_versions`, `agent_sessions`, `task_sessions`, `task_checkpoints`, `agent_intents`, `worker_leases`, `memory_records`, `graph_nodes`, `graph_edges`, `graph_anchors`, `execution_events`, `human_interactions`, `provider_usage`, `tool_executions`).
- Preserve **append-only immutability** on `execution_events` (DB trigger + repository design).
- When future phases add synthetic traffic, evidence, or decision records, link them through `GraphAnchorRow` (or additive foreign-keyed tables scoped by `tenant_id` using `UUIDString`) rather than duplicating graph storage or storing unbounded JSON blobs.

---

## 10. Frontend Navigation Proposal

Group cleanly without overcrowding:
- **Core:** Overview · AI Workspace · Tasks & Sessions · Agent Management · Workflow Builder
- **Intelligence & Graphs:** Traffic Intelligence *(Synthetic)* · Exploration Graph · Evidence Explorer
- **Governance & Platform:** Decisions · Approvals · Model Providers · Tools · Activity & Logs · Settings

Every page must clearly distinguish **real backend data** from **synthetic demonstration fixtures**, with honest empty/loading/error states and no unnecessary raw JSON.

---

## 11. Self-Hosting Requirements

- Single command: `cp deploy/community/.env.example deploy/community/.env && docker compose -f deploy/community/docker-compose.yml --env-file deploy/community/.env up -d --build`.
- Mandatory services only: `postgres:16-alpine`, `redis:7-alpine`, one-shot `migrate`, `backend`, `frontend`.
- Optional services behind profiles: `--profile streaming` (Redpanda), `--profile neo4j` (Neo4j).
- Internal Docker networking for DB/Redis; host bindings default to `127.0.0.1`.
- Fail-closed `bootstrap-admin` flow; public registration always creates `role="user"`.

---

## 12. Phased Implementation Roadmap (Summary)

Detailed acceptance criteria, dependencies, and exit gates live in [AUTONOMOUS_PLATFORM_ROADMAP.md](AUTONOMOUS_PLATFORM_ROADMAP.md):
- **Phase A:** Architecture & foundation (baseline lock, doc alignment, route/CI stability)
- **Phase B:** Agent runtime maturity (quiet mode, provider failover chain, DAG execution)
- **Phase C:** Traffic intelligence prototype (**synthetic fixtures only**)
- **Phase D:** Knowledge graph & evidence explorer (timeline filtering, evidence anchors)
- **Phase E:** Decision governance & simulated outcomes (policy schema, global approvals)
- **Phase F:** Unified dashboard & observability (original design system, synthetic/live labeling)
- **Phase G:** Documentation & open-source release preparation

---

## 13. Acceptance Criteria Overview

Each phase requires:
1. Automated unit & integration tests passing with zero weakened assertions.
2. Strict tenant isolation and RBAC verification on every new endpoint.
3. Clean PostgreSQL 16 migration upgrade/downgrade verification (when schema changes are introduced).
4. Frontend ESLint, Vitest, and production build green with accessible non-visual alternatives for graphs.
5. Explicit distinction between live persisted data and synthetic fixture data.

---

## 14. Dependencies & Technical Risks

| Risk | Severity | Mitigation |
| --- | --- | --- |
| Accidental AGPL-3.0 contamination from ARTEX | High | Keep repos separate; clean-room architecture notes only; never copy ARTEX code/assets. |
| Single-replica `BackgroundExecutionManager` limits | Medium | Document clearly for alpha; adopt Postgres/Redis job queue only when multi-replica HA is required. |
| Scope creep into live traffic capture or autonomous defence | High | Enforce synthetic-fixtures-only contract in Phases C & E; prohibit live blocking/interception. |
| Optional SOC tables diverging from community schema | Low | Keep 18 legacy SOC tables isolated from community core migrations. |
| Provider unconfigured errors mistaken for platform bugs | Low | Maintain explicit `configuration_status()`, honest error codes, and deterministic fallback labeling. |

---

## 15. License & Source-Code Separation Considerations

- **PhantomNet** is **MIT-licensed** (`LICENSE` at repo root).
- **ARTEX** is **AGPL-3.0-licensed** (`LICENSE` at repo root).
- Under AGPL-3.0, copying or deriving source code into PhantomNet would impose copyleft source-disclosure obligations incompatible with PhantomNet's MIT license.
- **Policy:** Design discussions, terminology comparisons, and high-level diagrams only. Zero code, SQL migrations, Dockerfile snippets, UI components, or skill templates copied from ARTEX.
