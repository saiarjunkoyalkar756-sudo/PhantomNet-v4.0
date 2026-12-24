# Phase K — Governed Autonomous Defence Architecture (Simulation-Only)

> **Status:** Implemented in `backend_api/governance/scenario_service.py` with zero database migrations.
> **Boundary:** Strictly synthetic datasets, offline tabletop exercises, and simulated outcomes. Zero live traffic inspection, zero operational blocking, zero firewall changes, zero endpoint isolation.

## Unified 10-Step Simulation Lifecycle
1. **Synthetic scenario generation** (`BUILTIN_SCENARIOS`, `is_synthetic=true`).
2. **Deterministic analysis** of synthetic fixture observations.
3. **Evidence collection & provenance** (SHA-256 `provenance_hash` + `evidence_refs`).
4. **Investigation summary** strictly separating `verified_facts` from `ai_hypothesis`.
5. **Confidence & uncertainty assessment** (`confidence`, `uncertainty_note`).
6. **Policy evaluation** via existing `governance.store.create_decision` & `evaluate_decision` (proposed as `phantomnet-scenario-agent` with `proposed_by_agent=True`).
7. **Human approval gate** via `governance.store.review_decision` (blocks agent self-approval via `SelfApprovalForbiddenError`; supports `approve`, `reject`, `cancel`).
8. **Simulated response outcome** via `governance.store.simulate_decision` (`is_simulated=true`).
9. **Simulated verification** confirming tabletop outcome with zero real-world side effects.
10. **Audit history & lessons learned** via append-only `execution_events` (propagating `trace_id`) and a new `MemoryRecordRow` tagged `["scenario", "lesson_learned", "ai_summary", "shared"]`.

## API Routes (Tenant-Scoped, RBAC-Enforced)
- `GET /api/platform/governance/scenarios` — lists tenant scenarios and built-in synthetic catalog.
- `POST /api/platform/governance/scenarios/run` — creates/evaluates a synthetic scenario (supports `idempotency_key` deduplication).
- `POST /api/platform/governance/scenarios/{scenario_id}/review` — human `approve` / `reject` / `cancel` gate.

## Limitations
- Built-in scenario catalog is offline synthetic fixtures only.
- No live telemetry ingestion, autonomous remediation, or network enforcement is implemented or enabled.
