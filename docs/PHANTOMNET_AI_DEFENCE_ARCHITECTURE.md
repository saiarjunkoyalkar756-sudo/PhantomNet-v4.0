# PhantomNet — AI Defence Architecture

**Version:** `1.0.0` (`backend_api/runtime/ai_defence_engine.py`)  
**Mode:** Simulation-first, zero new migrations, zero duplicate registries.

## Unified Pipeline

```text
synthetic_event
  -> event_understanding     (traffic_intel.pipeline.normalize_event)
  -> detection               (traffic_intel.pipeline.classify_events)
  -> correlation             (traffic_intel.pipeline.correlate_events)
  -> investigation           (runtime.investigation)
  -> evidence_analysis       (evidence refs merged & provenance preserved)
  -> multi_agent_reasoning   (multi_agent + orchestration_contract + autonomous_dispatch)
  -> risk_assessment         (risk_score, risk_tier, confidence, false_positive_risk)
  -> defence_recommendation  (explainable rationale; optional LLM + deterministic fallback)
  -> human_approval          (ALWAYS awaiting_human_approval, can_self_approve=false)
  -> simulated_response      (enforcement_enabled=false, enforcement_executed=false)
  -> recovery_evaluation     (runtime.recovery_service)
  -> learning                (runtime.knowledge_service + governance.evaluation)
```

## Persistence Contract
- Run summary: `GraphNodeRow(graph_scope='ai_defence_engine_run', node_type='defence_engine_run')`
- Audit event: `ExecutionEventRepository.append_event(..., action='ai_defence_engine.cycle_completed')`
- Strict tenant scoping on every query via `tenant_id`.
- Provider secrets isolated in Fernet-encrypted `provider_config_store.py` (`0600` perms), never returned in status or logs.
