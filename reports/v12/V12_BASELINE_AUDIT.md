# PhantomNet V1.2 — Baseline Audit

- **Branch:** `feat/platform-v0.2-polish`
- **Starting HEAD:** `ec9f6dfe23e0814fce4d7bb69e5f3de9f2743a5b` (`feat(v1.1): integrate cross-domain investigation context`)
- **Safety posture:** `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false`. All 4 live adapters/transports remain disabled.

## V1.2 Intelligence & Analyst Gaps Addressed
1. **No structured `evidence_completeness` score:** V0.6/V0.7 exposes `quality` (`high`/`medium`/`low`/`none`) but lacks a transparent component breakdown (`0.0..1.0`).
2. **No `correlation_explanations` or `claim_traceability`:** Conclusions are summarized as prose strings rather than structured claim→evidence mappings with `observed`/`inferred`/`hypothesis` labels.
3. **No `confidence_calibration` disclosure:** Reports need an explicit statement distinguishing deterministic heuristic weights from empirically calibrated real-world probabilities.
4. **No persisted analyst review annotations on V0.6/V0.7 reports:** Analysts cannot record notes or review statuses (`needs_review`, `verified_offline`, `false_positive`, `escalated`) linked to a specific `report_id`.

## Reuse Strategy
- Zero new agents, zero database migrations, zero duplicate storage tables.
- Analyst annotations persist via `GraphNodeRow(graph_scope="v12_analyst_note")` and `ExecutionEventRepository`.
