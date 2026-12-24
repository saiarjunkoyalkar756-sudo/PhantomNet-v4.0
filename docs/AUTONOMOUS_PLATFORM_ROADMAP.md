# PhantomNet — Autonomous Platform Evolution Roadmap

> **Product vision:** An open-source, self-hosted, MIT-licensed autonomous AI platform with persistent agents, synthetic traffic-intelligence visualization, evidence-based analysis, shared memory, knowledge graphs, governed decisions, and a modern dashboard.
> **Companion document:** [ARTEX_ARCHITECTURE_COMPARISON.md](ARTEX_ARCHITECTURE_COMPARISON.md)
> **Non-operational boundary:** No live packet capture, offensive security execution, or automated blocking/containment actions are included in this roadmap.

---

## Phase A — Architecture & Foundation *(Current baseline)*

**Objective:** Lock the clean single-node self-hosted foundation (`v0.2` polish) before adding new modules.

- **Scope:**
  - Verified PostgreSQL 16 + Redis 7 community Docker Compose stack with one-shot Alembic migration (`d4e5f6a7b8c0`).
  - Fail-closed first-admin bootstrap (`pg_advisory_xact_lock`) and strict RBAC (`role="user"` on public registration).
  - Resolved FastAPI `/memory/search` route-ordering defect.
  - Enabled CI verification trigger on `feat/platform-v0.2-polish`.
  - Documented repository separation and MIT vs. AGPL-3.0 boundaries.
- **Acceptance criteria:**
  - Clean-install Docker PG16 E2E exits `0` with post-restart persistence and zero cross-tenant rows.
  - Backend regression suite, frontend ESLint, Vitest, and Vite production build pass.
  - `v0.1.0-alpha.1` tag remains immutable at `0a983497dcddeecdde1043dee1666de494aa59a9`.
- **Dependencies:** None (ready for commit/push approval).

---

## Phase B — Agent Runtime Maturity

**Objective:** Strengthen PhantomNet's existing `backend_api/runtime/` engine without replacing it.

- **Scope:**
  - Add planner **quiet-mode** fingerprinting so unchanged goals do not trigger redundant LLM wake-ups.
  - Add optional **multi-provider failover chain** in `llm_client.py` (using existing Gemini, OpenAI, and Ollama adapters; no secrets exposed).
  - Connect saved `WorkflowBuilderPage` DAG definitions to supervised step execution where supported (or keep clear read-only status for unsupported node types).
  - Add bounded **untrusted-output framing** around external tool results before passing them back to planner/worker prompts.
  - Keep `BackgroundExecutionManager` limitations documented until a multi-replica queue is explicitly approved.
- **Acceptance criteria:**
  - Deterministic tests verify quiet mode suppresses redundant planner invocations.
  - Provider failover tests verify clean fallback on `rate_limited` / `provider_error` without leaking API keys.
  - All task lifecycle transitions, checkpoints, and SSE events remain append-only and tenant-scoped.
- **Dependencies:** Phase A merged and CI green.

---

## Phase C — Traffic Intelligence Prototype *(Synthetic Data Only — Implemented)*

**Objective:** Deliver a non-operational traffic-intelligence visualization module powered exclusively by generated synthetic fixtures.

**Implemented in this branch:** `backend_api/traffic_intel/` (`models.py`, `pipeline.py`, `fixtures.py`, `store.py`), `backend_api/gateway_service/traffic_intel_routes.py`, `/traffic-intelligence` React page (`TrafficIntelligencePage.jsx`), `docs/TRAFFIC_INTELLIGENCE.md`, and backend/frontend tests — reusing existing PostgreSQL `graph_nodes` (`graph_scope="traffic_synthetic"`) with zero migrations.

- **Scope:**
  - Canonical normalized event envelope (timestamp, source/destination labels, protocol label, category, severity tag, fixture origin flag).
  - Synthetic fixture loader for repeatable demonstrations (no live interfaces, no pcap capture, no external target traffic).
  - Deterministic event correlation rules producing explainable synthetic classifications.
  - Evidence references linking correlated synthetic events to stored artifacts.
  - Dedicated **Traffic Intelligence (Synthetic)** view with timeline explorer, filters, and explicit synthetic-data banner.
- **Acceptance criteria:**
  - Zero network interface bindings, packet-capture libraries, or outbound target calls.
  - Every synthetic record carries `is_synthetic: true` and is visually badged in the UI.
  - Authenticated users can filter, inspect correlation explanations, and navigate to linked evidence without raw JSON dumps.
- **Dependencies:** Phase A complete; additive migration only if persisted synthetic tables are approved.

---

## Phase D — Knowledge Graph & Evidence Explorer *(Implemented)*

**Objective:** Evolve the existing PostgreSQL Context/Execution dual-graph experience into a timeline-aware evidence explorer.

**Implemented in this branch:** `backend_api/evidence_explorer/service.py`, `backend_api/gateway_service/evidence_routes.py`, `/evidence` React page (`EvidenceExplorerPage.jsx`), `docs/EVIDENCE_EXPLORER.md`, and backend/frontend tests — zero migrations, reference-only projection across all 7 entity types.

- **Scope:**
  - Reuse `PostgresTenantGraphStore`, `graph_sync.py`, and `GraphAnchorRow` (no mandatory Neo4j).
  - Link synthetic traffic events, evidence records, tasks, and agents through tenant-scoped anchors.
  - Add timeline filtering on `ExplorationGraphPage.jsx` so users can inspect how graph knowledge evolved over time.
  - Build a dedicated **Evidence Explorer** view showing provenance chains and keeping bound evidence intact even when raw synthetic timelines are pruned.
  - Maintain accessible semantic `<table>` list alternatives alongside interactive React Flow / D3 graphs.
- **Acceptance criteria:**
  - Composite tenant and graph-scope isolation enforced at the PostgreSQL level.
  - Graph-to-evidence navigation works in both visual and accessible list modes.
  - Performance remains responsive on graphs with >250 nodes (filtering/notice behavior preserved).
- **Dependencies:** Phases B and C (for full event-to-evidence anchoring).

---

## Phase E — Decision Governance & Simulated Outcomes *(Implemented)*

**Objective:** Provide a transparent, policy-driven decision and human-approval prototype without live enforcement.

**Implemented in this branch:** `backend_api/governance/` (`models.py`, `policy.py`, `simulator.py`, `store.py`), `backend_api/gateway_service/governance_routes.py`, `/decisions` React page (`DecisionsPage.jsx`), `docs/DECISION_GOVERNANCE.md`, and backend/frontend tests — reusing PostgreSQL `graph_nodes` (`graph_scope="governance_decisions"`) and append-only `execution_events` with zero migrations.

- **Scope:**
  - Declarative policy definitions (conditions, required reviewer role, rationale template).
  - Decision records capturing explanation, confidence/uncertainty score, supporting evidence IDs, and policy reference.
  - Unified cross-task **Approvals** inbox building on existing `HumanInteractionRow` patterns.
  - **Simulated outcome ledger** showing hypothetical "what would happen" results for approved/rejected decisions.
  - Immutable audit history recording actor, timestamp, and decision rationale.
- **Acceptance criteria:**
  - Zero live blocking, firewall modification, or automated containment calls.
  - Decisions clearly display confidence, uncertainty, and simulated-only labels.
  - Unauthorized roles cannot approve or mutate decisions (verified by RBAC & tenant isolation tests).
- **Dependencies:** Phase D evidence references; additive schema review before migrations.

---

## Phase F — Unified Dashboard & Observability *(Implemented)*

**Objective:** Unify all modules under an original, polished PhantomNet visual identity.

**Implemented in this branch:** `OverviewPage.jsx` unifies Tasks, Agents, Sessions, Events, secret-free Providers, synthetic Traffic Intelligence, Evidence Explorer, and simulation-only Decision Governance via `Promise.allSettled(...)` with partial-failure banners, explicit `Synthetic` / `Simulation Only` / `Unavailable` states, and `docs/UNIFIED_DASHBOARD.md`.

- **Scope:**
  - Consistent navigation covering Overview, AI Workspace, Tasks, Agents, Workflows, Traffic Intelligence *(Synthetic)*, Exploration Graph, Evidence Explorer, Decisions, Approvals, Providers, Tools, Activity & Logs, and Settings.
  - Light, dark, and system theme parity; responsive desktop and mobile layouts.
  - Clear **Live Backend Data** vs. **Synthetic Fixture** indicators across every page.
  - Honest empty, loading, error, and success states with no fake success messages and minimal raw JSON exposure.
  - System health view summarizing database, Redis, graph backend posture, and provider configuration readiness without exposing secrets.
- **Acceptance criteria:**
  - ESLint, Vitest, and Vite production build pass.
  - Manual/browser check confirms zero console errors and usable mobile navigation.
  - No demo fixtures leak into authenticated production mode unless explicitly labeled synthetic.
- **Dependencies:** Phases C–E APIs finalized.

---

## Phase G — Documentation & Open-Source Release Preparation

**Objective:** Prepare PhantomNet for a repeatable, contributor-friendly open-source community release.

## Phase H — Defence Readiness Foundation *(Implemented — Synthetic & Simulation Only)*

**Implemented in this branch:** `backend_api/telemetry/`, `backend_api/detection/`, `backend_api/response_providers/`, `backend_api/gateway_service/defence_routes.py`, `/defence-readiness` React page (`DefenceReadinessPage.jsx`), docs (`TELEMETRY_ARCHITECTURE.md`, `DETECTION_ENGINE.md`, `RESPONSE_PROVIDER_ARCHITECTURE.md`, `PHASE_H_IMPLEMENTATION.md`), and backend/frontend tests — zero migrations, zero live enforcement.

- **Scope:**
  - Update `README.md`, `docs/SELF_HOSTING.md`, `docs/PROVIDERS.md`, and module guides to match shipped capabilities honestly.
  - Verify clean-room MIT license compliance (confirm zero ARTEX code/assets anywhere in the repo).
  - Run full CI matrix (PostgreSQL 16 migrations up/down/up, backend pytest, frontend lint/test/build, Docker Compose build & clean-install E2E).
  - Publish release notes clearly distinguishing implemented features, synthetic prototypes, optional SOC modules, and single-node alpha/beta limitations.
- **Acceptance criteria:**
  - Fresh clone + `.env` + `docker compose up -d --build` reaches healthy state with zero manual SQL steps.
  - All CI checks green on the release commit.
  - Release tag and GitHub Release created only after explicit maintainer approval.
- **Dependencies:** Phase F complete.

---

## Guiding Constraints Across All Phases

1. **PostgreSQL 16 first** — Neo4j and Redpanda remain optional Compose profiles.
2. **MIT cleanliness** — ARTEX is an architectural reference only; never copy its AGPL-3.0 code.
3. **Incremental evolution** — Reuse existing PhantomNet runtime, studio, graph, and auth architecture.
4. **Honesty by default** — Clearly distinguish live data vs. synthetic fixtures, LLM output vs. deterministic fallback, and simulated outcomes vs. real actions.
5. **Security & isolation** — Every persisted table and API route enforces `tenant_id` scoping, RBAC, and secret-free responses.
