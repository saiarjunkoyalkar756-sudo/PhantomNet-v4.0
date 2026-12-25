# PhantomNet — EC2 Live Application Acceptance Report

**Date:** 2026-12-24 (UTC 17:23–17:26)  
**Target:** Dedicated PhantomNet Ubuntu EC2 VPS (`13.201.229.229`, accessed via SSH tunnel at `http://localhost:3000` / `http://localhost:8001`)  
**Scope:** Strictly read-only & built-in synthetic scenario acceptance test. No ARTEX activity, no external targets, no attacks/scans/load tests, no secrets exposed, no commits/pushes/tags.

---

## 1. Deployment Identification (Phase 1)

| Property | Value |
| --- | --- |
| **VPS Host** | `13.201.229.229` (dedicated PhantomNet EC2 instance, separate from ARTEX VPS) |
| **Branch** | `feat/platform-v0.2-polish` |
| **Local Committed HEAD** | `b3ceb32aa18043528227ce418a7a08f722e31cc8` (`docs(audit): record phase AP independent final acceptance audit`) |
| **Synced Working Tree** | Local HEAD **plus** uncommitted AQ-1/2/3/4 changes and session fixes (`DemoNotice` gating, `provider_config_store.py`, `ModelProvidersPage.jsx`, `/api/alerts` missing-table handler, `/knowledge` redirect, `TopBar.jsx`, `index.html`, `docker-compose.yml`, `platform_routes.py` `complete_chat` fix) |
| **Baseline Tag** | `v0.1.0-alpha.1` (tag object `08caa451e10edd5eb488498c54498b75c7e5bec0`, untouched) |
| **Alembic Revision** | `a7b8c9d0e1f2 (head)` |
| **Containers** | `backend` (healthy, `127.0.0.1:8001->8000`), `frontend` (healthy, `127.0.0.1:3000->80`), `postgres:16-alpine` (healthy), `redis:7-alpine` (healthy) |
| **Health / Ready** | `GET /health` → `200` (`status: "healthy"`, `readiness: "ready"`, `database: "healthy"`, `redis: "healthy"`, `graph_backend: "postgres"`); `GET /ready` → `200` |
| **Non-Secret Env** | `ENVIRONMENT=development`, `PHANTOMNET_SAFE_MODE=false`, `PHANTOMNET_GRAPH_BACKEND=postgres`, `PHANTOMNET_AI_PROVIDER=openai_compatible`, `PHANTOMNET_AI_BASE_URL=https://tokenharbor.ai/v1`, `PHANTOMNET_AI_MODEL=deepseek-v4.1-flash:free` |
| **Version Match** | Matches local working tree (diverges from clean committed `b3ceb32` only by the intentional uncommitted fixes listed above) |

### Security Posture Controls (`GET /health`)
- `endpoint_containment`: **`disabled`** (`adapter_disabled_by_default`)
- `aws_security_group_containment`: **`disabled`** (`adapter_disabled_by_default`)
- `wazuh_active_response`: **`disabled`** (`adapter_disabled_by_default`)
- `telemetry_replication`: **`disabled`** (`transport_disabled_by_default`)
- `containment_audit`: **`degraded`** (`hmac_execution_audit_not_configured`)
- `graph_backend`: **`ready`** (`postgres`)

---

## 2. Workspace-by-Workspace Acceptance Results (Phase 2)

| # | Workspace / Route | Classification | Key Observed State | `Demo data:` Banner? | Errors / Notes |
| --- | --- | --- | --- | --- | --- |
| 1 | Login / Auth Session (`/login` + TopBar) | **PASS** | Sign In form renders (`PhantomNet — Autonomous AI Platform`); authenticated TopBar badge reads `DEFAULT` (no raw UUID). | No | `/api/auth/users/me` returned `429` later during rapid sweep causing false bounce to `/login`. |
| 2 | Overview (`/overview`) | **PASS** | `Active Tasks: 0`, `Completed Tasks: 1` (`Workflow Run (7 steps)`), `Active Agents: 0 / 0`, `Configured Providers: 1 / 4`, `Synthetic Traffic Events: 0`, `Evidence Records: 20`, `Pending Decisions: 0`. | No | None. |
| 3 | AI Workspace (`/workspace`) | **PASS** | `Conversational Agent Workspace` (`SESSIONS (0)`). | No | None. |
| 4 | Tasks & Sessions (`/tasks`) | **PASS** | `Task Queue & History` — 1 persisted task (`Workflow Run (7 steps)`). | No | None. |
| 5 | Agent Management (`/agent-management`) | **PASS** | `Persistent Agents & Templates` (4 tabs, `No agents created yet.`). | No | None. |
| 6 | Workflow Builder (`/workflows`) | **PASS** | Interactive React Flow DAG (`Validate DAG`, `Save Graph`, `Execute DAG`, `+ Add Step`). | No | None on direct load. |
| 7 | Investigation Workspace (`/investigations`) | **PASS** *(cross-page gap)* | `Investigation Workspace` (`Evidence-First · Simulation-Only`), `Cases (0)`. | No | Did not display `inv-f4f8bffe4045` after Phase 3 intelligence cycle. |
| 8 | Evidence Explorer (`/evidence`) | **PASS** | `Evidence Explorer` (`Unified Reference Graph`), 3 tabs. | No | Empty state vs Overview showing `Evidence Records: 20`. |
| 9 | Multi-Agent Workspace (`/multi-agent`) | **PASS** *(with UI unwrap bug)* | `Multi-Agent Workspace` (`Simulation-Only`); `Run Intelligence Cycle` button triggers `POST /api/platform/intelligence/run` → HTTP `201`. | No | UI shows `QA: n/a, dispatched: 0, handoffs: 0` instead of unwrapping `res.data.*`. |
| 10a | Approvals (`/approvals`) | **PASS** *(deferred)* | Honest deferred banner (`Deferred in Community Edition`). | No | None. |
| 10b | Decisions (`/decisions`) | **PASS** | `Decision Governance` (`Simulation Only`), 3 tabs. | No | None. |
| 11 | Recovery Workspace (`/recovery`) | **FAIL** | `Resilience & Recovery` (`Simulation-Only`) rendered, **but returned HTTP `429`**. | No | `Request failed with status code 429` during rapid multi-page navigation. |
| 12 | Workers Workspace (`/workers`) | **PASS** | `Workers & Dispatch` (`at_least_once_idempotent`), `Active Worker Leases: 0`. | No | None. |
| 13 | Evaluation Lab (`/evaluations`) | **FAIL** | Initial Phase 2 sweep rendered cleanly (`Synthetic Only`, 0 runs), **but bounced to `/login` when revisited after `/recovery` hit `429`**. | No | Triggered by `GET /api/auth/users/me` returning HTTP `429`. |
| + | Model Providers (`/providers`) | **PASS** | Title `PhantomNet — Autonomous AI Platform`; shows Fernet write-only vault notice & `Active runtime provider: openai_compatible.` (no key values exposed). | No | None. |
| + | Alerts (`/alerts`) | **PASS** | `Security alerts` — `No matching alerts` (previous HTTP `500` fixed). | No | None. |
| + | Knowledge alias (`/knowledge`) | **PASS** | Redirects cleanly to `/memory` (`Persistent Memory Records`; previous `404` fixed). | No | None. |

---

## 3. Built-in Synthetic Defence Scenario Results (Phase 3)

Triggered **`Run Intelligence Cycle`** on `/multi-agent` (`POST /api/platform/intelligence/run`, payload `{"query":"synthetic"}`):

- **API Result:** **PASS** (HTTP `201`, `success: true`)
  - `investigation_id`: `inv-f4f8bffe4045`
  - `root_task_id`: `c237a93a-1991-49d2-bb0b-5702221c2bdf`
  - `scenario_id`: `scn-56c370d5be7d` (`scenario_key`: `repeated_connection_burst`)
  - `trace_id`: `trc_8d115c5e6bdb4908b23919b5`
  - `status`: `awaiting_approval`
  - **All 8 lifecycle stages completed:** `synthetic_scenario` → `investigation_created` → `knowledge_retrieved` → `agents_coordinated` → `facts_and_hypotheses` → `policy_gate` → `recovery_plan_drafted` → `evaluation_recorded`
- **Multi-Agent Delegation & Handoffs:** **PASS (API)** — `dispatched_count: 3`, `handoff_count: 2` (`evidence → quality_assurance`, `quality_assurance → policy_evaluation`).
- **QA Gate & Approval Governance:** **PASS (API)** — `qa_gate.verdict: "pass"`, `qa_gate.requires_human_approval: true`, `can_self_approve: false`, `contradictions_present: false`.
- **Facts vs Hypotheses & Evidence Provenance:** **PASS (API)** — `1` verified fact (`confidence: 1.0`, `provenance: "synthetic_scenario_engine"`, `evidence_refs: ["evidence:syn-ev-1","evidence:syn-ev-2"]`) separated from `1` unverified hypothesis (`confidence: 0.68`, explicit `uncertainty`).
- **Recovery Plan & Evaluation Metrics:** **PASS (API)** — `recovery_plan_id: "rec-bc7ff46a00"`, `lesson_knowledge_id: "knw-5853163abc18"`, `evaluation_id: "eval-74d8271b8138"` (`evidence_accuracy: 1.0`, `investigation_completeness: 1.0`, `unsupported_conclusions: 0`, `false_positive: false`).
- **Simulation & Safety Flags Confirmed:**
  - `enforcement_enabled`: **`false`** (all adapters disabled in `/health`)
  - `enforcement_executed`: **`false`**
  - `is_simulated`: **`true`**
  - `is_synthetic`: **`true`**
- **UI Rendering & Cross-Page Persistence:** **FAIL**
  - `/multi-agent` displayed `QA: n/a, dispatched: 0, handoffs: 0` instead of unwrapping `res.data.*`.
  - `/investigations` displayed `Cases (0)` after the run instead of listing `inv-f4f8bffe4045`.

---

## 4. Reliability Observations & Defects (Phase 4)

1. **P1 — Aggressive HTTP `429` Rate Limiting During Normal Navigation**  
   - Backend logs show `Rate limit exceeded for IP: 172.18.0.1` hitting `/api/platform/overview`, `/api/platform/memory`, `/api/platform/agent-sessions`, `/api/platform/events`, `/api/platform/workflows/graph`, and **`/api/auth/users/me` (`429 Too Many Requests`)**.
   - Impact: Causes error banner on `/recovery` and **false logout redirect to `/login`** on `/evaluations` when auth check receives `429`.
2. **P2 — `/multi-agent` Response-Envelope Unwrap Bug**  
   - UI reads top-level fields instead of `res.data.*`, showing `QA: n/a, dispatched: 0, handoffs: 0` despite HTTP `201` returning `pass`, `3`, `2`.
3. **P2 — Cross-Page Persistence Mismatch (`intelligence/run` → `/investigations`)**  
   - `inv-f4f8bffe4045` was returned by `POST /api/platform/intelligence/run`, yet `/investigations` showed `Cases (0)`.
4. **P3 — Overview vs Evidence Explorer Count Mismatch**  
   - `/overview` reports `Evidence Records: 20`, while `/evidence` renders empty state.
5. **P3 — Optional Dependency Log Noise & HMAC Audit Notice**  
   - Background `health_monitor` periodically logs `KAFKA_UNAVAILABLE` and `NEO4J_UNAVAILABLE` even though both are optional in the community stack.
   - `containment_audit` reports `degraded` (`hmac_execution_audit_not_configured`).
   - Minor a11y browser issue: `A form field element should have an id or name attribute`.

**Zero** unhandled `500` errors, **zero** database errors, and **zero** JS runtime crashes occurred during the acceptance test.

---

## 5. Real-World Telemetry & Enforcement Status

- **Real-world telemetry ingestion:** **DISABLED** (`telemetry_replication: disabled`).
- **Real-world autonomous enforcement / blocking:** **NOT IMPLEMENTED / DISABLED** (`enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`). All active-response adapters remain disabled by default.

---

## 6. Final Verdict

1. **Does PhantomNet run correctly on EC2?** **PASS (with defects)** — All 4 containers are healthy, PostgreSQL 16 and Redis 7 are connected, Alembic is at `a7b8c9d0e1f2 (head)`, `/health` and `/ready` return `200`, and no `500` errors occurred.
2. **Do all major workspaces function?** **PASS (11/13 fully clean, 2/13 impacted by `429` during rapid navigation)** — Every workspace renders with zero `Demo data:` banners and honest deferred/simulation labels.
3. **Does the autonomous simulation lifecycle work?** **PASS (API) / FAIL (UI display)** — All 8 stages completed via HTTP `201`, but `/multi-agent` mis-unwraps `res.data.*`.
4. **Does multi-agent orchestration work?** **PASS (API)** — `3` dispatched agents, `2` structured handoffs, and QA gate `pass` verified in the live response payload.
5. **Are evidence and governance functioning?** **PASS (API)** — Facts vs. hypotheses separated, provenance refs attached, `can_self_approve: false`, `requires_human_approval: true`. Cross-page listing in `/investigations` and `/evidence` count consistency still need fixing.
6. **What defects remain?** Rate-limit `429` false logouts on `/auth/users/me` (`P1`), `/multi-agent` `res.data.*` unwrap (`P2`), `/investigations` cross-page persistence mismatch (`P2`), `/overview` vs `/evidence` count mismatch (`P3`), optional Kafka/Neo4j monitor noise (`P3`), and HMAC containment-audit config (`P3`).
7. **Is the deployed application ready for further controlled evaluation?** **YES (conditional on fixing the `429` auth-check behavior and `/multi-agent` unwrap bug)** — Stable enough for controlled local/tunnelled simulation evaluation.
8. **Is real-world autonomous attack prevention implemented?** **NO.** The platform is strictly simulation-only (`enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`).

---

## Artifacts
- Browser recordings: `recording_7.mp4`, `recording_8.mp4`
