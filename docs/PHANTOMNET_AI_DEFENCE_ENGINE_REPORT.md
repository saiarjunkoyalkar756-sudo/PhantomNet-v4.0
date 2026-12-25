# PhantomNet — AI Defence Engine Report

**Date:** 2026-12-25  
**Branch:** `feat/platform-v0.2-polish`  
**Engine Version:** `1.0.0` (`backend_api/runtime/ai_defence_engine.py`)  
**Mode:** Strictly offline synthetic simulation (`is_synthetic=true`, `is_simulated=true`, `enforcement_enabled=false`, `enforcement_executed=false`, `can_self_approve=false`).

---

## 1. Architecture Summary

PhantomNet now has a **unified AI Defence Engine** (`backend_api/runtime/ai_defence_engine.py`) built directly on top of the existing platform subsystems — **zero duplicate registries, zero duplicate databases, and zero new Alembic migrations**:

- Reuses **`backend_api/traffic_intel/`** (`generate_synthetic_dataset`, `normalize_event`, `correlate_events`, `classify_events`)
- Reuses **`backend_api/runtime/intelligence_engine.py`** (`run_autonomous_intelligence_cycle`)
- Reuses **`backend_api/runtime/orchestration_contract.py`** (`SharedInvestigationContext`, structured handoffs, `evaluate_qa_gate`)
- Reuses **`backend_api/runtime/multi_agent.py`** (role registry, delegation, scrubbed messaging)
- Reuses **`backend_api/runtime/investigation.py`**, **`knowledge_service.py`**, **`recovery_service.py`**, and **`governance/evaluation.py`**
- Reuses **`backend_api/gateway_service/llm_client.py`** & **`provider_config_store.py`** (configurable `gemini`, `openai`, `openai_compatible`, `ollama` with secret-free status and guaranteed deterministic offline fallback)
- Persists immutable runs in existing **`GraphNodeRow(graph_scope='ai_defence_engine_run')`** and appends **`ai_defence_engine.cycle_completed`** to **`execution_events`**

## 2. Ten Specialist AI Agent Roles

| # | Role Key | Title | Existing Role Ref | Produces Verified Facts? | Can Self-Approve? |
| --- | --- | --- | --- | --- | --- |
| 1 | `detection_intelligence` | Detection Intelligence Agent | `detection_triage` | No | No |
| 2 | `investigation` | Investigation Agent | `investigation` | No | No |
| 3 | `threat_intelligence` | Threat Intelligence Agent | `threat_intel` | No | No |
| 4 | `evidence` | Evidence Agent | `evidence` | **Yes** | No |
| 5 | `correlation` | Correlation Agent | `correlation` | No | No |
| 6 | `risk_analysis` | Risk Analysis Agent | `risk_assessment` | No | No |
| 7 | `defence_strategy` | Defence Strategy Agent | `policy_evaluation` | No | No |
| 8 | `recovery` | Recovery Agent | `recovery_planning` | No | No |
| 9 | `quality_assurance` | QA Agent | `quality_assurance` | No | No |
| 10 | `learning` | Learning Agent | `knowledge_curation` | No | No |

## 3. Unified 13-Stage Lifecycle

```text
synthetic_event
  -> event_understanding
  -> detection
  -> correlation
  -> investigation
  -> evidence_analysis
  -> multi_agent_reasoning
  -> risk_assessment
  -> defence_recommendation
  -> human_approval          (always awaiting_human_approval, can_self_approve=false)
  -> simulated_response      (enforcement_enabled=false, enforcement_executed=false)
  -> recovery_evaluation
  -> learning
```

## 4. API Endpoints (`backend_api/gateway_service/platform_routes.py`)

- `GET /api/platform/defence-engine/status` — Engine version, 10 specialist agents, 13 lifecycle stages, secret-free LLM provider health, connected workspaces, safety flags.
- `GET /api/platform/defence-engine/runs` — Tenant-scoped history of persisted AI Defence Engine runs.
- `POST /api/platform/defence-engine/run` — Executes one full 13-stage synthetic cycle (`scenario_key`, `traffic_scenario`, `use_llm`, `expected_review_required`), persisting outputs to PostgreSQL.

## 5. End-to-End Verification

Executed:
```powershell
python -m pytest tests/test_ai_defence_engine.py tests/test_phase_al_intelligence_engine.py tests/test_phase_am_orchestration.py tests/test_phase_an_eval_lab.py -q
```
**Actual Result:** **`8 passed, 4 warnings in 2.92s`** (exit `0`).

Verified in `test_defence_engine_status_and_13_stage_end_to_end`:
1. All **10** specialist agents present; `can_self_approve=False` for every role.
2. All **13** lifecycle stages executed in exact order.
3. Synthetic events normalized, correlated, and classified; pipeline evidence refs merged with investigation evidence refs.
4. Risk assessment (`risk_score`, `risk_tier`, `confidence`, `false_positive_risk`) generated.
5. Explainable defensive recommendation produced with deterministic fallback when `use_llm=False` (and optional LLM synthesis with scrubbed errors + fallback when `use_llm=True`).
6. Agent consensus & QA disagreement list populated.
7. Approval gate enforced (`status="awaiting_human_approval"`, `requires_human_approval=True`, `can_self_approve=False`).
8. Simulated response recorded (`enforcement_enabled=False`, `enforcement_executed=False`, `is_simulated=True`).
9. Recovery plan ID & evaluation ID generated and persisted.
10. Strict tenant isolation verified (`tenant_a` sees `1` run; `tenant_b` sees `[]`).

## 6. Safety Boundaries & Honest Limitations

- **Simulation-only:** No live network monitoring, active scanning, exploitation, or automated enforcement.
- **UI integration status:** Backend endpoints are live in local code (`status`, `runs`, `run`); dedicated UI wiring for `defence-engine` status/history is the natural next step (not claimed complete until built and tested in the browser).
- **LLM reasoning vs. detection:** Classification and correlation remain deterministic rule-based; LLM synthesis is optional with guaranteed offline fallback.
