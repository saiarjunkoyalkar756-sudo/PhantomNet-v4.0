# PhantomNet Phase AL — Autonomous Intelligence Engine

## Status
**LOCAL ACCEPTANCE PASS** (simulation-only, zero new database migrations).

## Architecture
`backend_api/runtime/intelligence_engine.py` unifies PhantomNet's existing subsystems into a single state-driven, evidence-grounded lifecycle without duplicating storage engines:

```text
synthetic_scenario -> root_task -> investigation -> knowledge_retrieval & conflict_check ->
multi_agent_delegation (investigation, evidence, quality_assurance) -> handoff_message ->
verified_fact vs ai_hypothesis separation -> awaiting_human_approval (no self-approval) ->
recovery_plan_draft -> lesson_learned -> evaluation_run -> ground_truth_reasoning_metrics
```

## API Endpoint
- `POST /api/platform/intelligence/run` (`cases:write`) — runs one reproducible, simulation-only intelligence cycle and halts at `awaiting_approval`.

## Evidence-Grounded Safeguards
- Facts and hypotheses remain structurally separate (`provenance`, `uncertainty`, `evidence_refs`).
- `evaluate_reasoning_quality()` measures `evidence_accuracy`, `investigation_completeness`, `unsupported_conclusions`, `contradictions_detected`, and `false_positive`.
- Unsupported hypotheses are flagged (`hypothesis_missing_evidence_ref`) and never promoted to `verified_fact`.
- Strictly sets `is_synthetic=True`, `is_simulated=True`, `enforcement_executed=False`, and `can_self_approve=False`.

## Honest Limitation
Simulation success does **not** prove real-world attack prevention. No live telemetry collection, scanning, blocking, firewall modification, or automated enforcement is implemented.
