# PhantomNet V0.7 — Acceptance Matrix

| Gate | Status | Evidence |
|---|---|---|
| 1. Independent synthetic evaluation is reproducible | PASS | `scripts/evaluate_v07_independent.py` exit `0` (`14/14`) |
| 2. Held-out fixtures separate from development fixtures | PASS | `tests/fixtures/v07_independent_eval_set.json` (SHA-256 `376C166C...`) distinct from `test_v06_decision_quality.py` |
| 3. Evidence traceability verified | PASS | Direct `agent_ref_audit` + `duplicate_event_id_list` + `missing/malformed_timestamp_event_ids` |
| 4. Contradictions & unsupported claims handled correctly | PASS | `v07-s03`, `v07-s06`, `v07-s07`, `v07-s11`, `v07-s13` rejected (`TP=6, FP=0, FN=0`) |
| 5. Decision-quality output remains explainable | PASS | `risk_confidence_explanation`, `cannot_conclude`, `evidence_status`, `evaluation_limitations` |
| 6. Partial failures do not corrupt investigations | PASS | `v07-s10` isolated `dns_intelligence` failure cleanly |
| 7. Persistence & tenant-isolation regressions pass | PASS | `tests/test_v07_trust_reliability.py` & `tests/test_v06_decision_quality.py` (inside `25 passed`, exit `0`) |
| 8. Frontend panels display actual API results | PASS | `V06DecisionQualityPanel.jsx` + Vitest (`20/20` files, `59/59` tests, exit `0`) |
| 9. Full backend & frontend validation succeeds | PASS | pytest `25 passed` (exit `0`), ESLint `0/0`, Vitest `59/59`, Vite build `16.71s` |
| 10. All safety invariants remain unchanged | PASS | `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false`, 4 live adapters spied/uncalled |
| 11. All reports contain actual validation evidence | PASS | `reports/v07/*` |
