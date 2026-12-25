# PhantomNet V0.7 — Evaluation Methodology

## 1. Dataset Provenance & Separation
- **Held-out synthetic evaluation fixture:** `tests/fixtures/v07_independent_eval_set.json`
- **Dataset ID:** `v07-independent-synthetic-eval-v1`
- **SHA-256:** `376C166C06D8EC74D8650F1A0C590573EAF097102F5B1C4D3BA8738FF9CBE355`
- **Split:** `held_out_evaluation` (14 independently authored scenarios).
- **Separation from development fixtures:** Distinct event IDs (`ind-*`), distinct RFC 5737 TEST-NET-3 source addresses (`203.0.113.*`), distinct hostnames (`host-alpha`..`host-nu`), and distinct scenarios from `tests/test_v06_decision_quality.py` (`v06_eval`, `198.51.100.*`).
- **Runner:** `scripts/evaluate_v07_independent.py` (deterministic offline execution, SQLite in-memory persistence, zero live traffic, zero LLMs, zero live adapters).

## 2. Scenario Categories (14 Total)
1. `benign_activity` (`v07-s01-benign-multi-source`)
2. `ambiguous_evidence` (`v07-s02-ambiguous-failures-only`)
3. `contradictory_agent_findings` (`v07-s03-contradictory-agent-findings`)
4. `duplicate_evidence` (`v07-s04-duplicate-evidence`)
5. `missing_evidence` (`v07-s05-missing-evidence`)
6. `incorrect_evidence_reference` (`v07-s06-incorrect-evidence-ref`)
7. `fabricated_evidence_reference` (`v07-s07-fabricated-evidence-ref`)
8. `malformed_timestamps` (`v07-s08-malformed-timestamps`)
9. `incomplete_investigation_context` (`v07-s09-incomplete-context`)
10. `partial_agent_failure` (`v07-s10-partial-agent-failure`)
11. `high_severity_low_confidence` (`v07-s11-high-severity-low-confidence`)
12. `low_severity_high_confidence` (`v07-s12-low-severity-high-confidence`)
13. `unsupported_compromise_assumption` (`v07-s13-unsupported-compromise-assumption`)
14. `cross_domain_attack_chain_ambiguity` (`v07-s14-cross-domain-ambiguity`)

## 3. Metric Definitions
- **Dispute-detection confusion matrix:** Binary classification on whether the engine accurately flags `consensus.outcome == "disputed"` when contradictory findings, unsupported claims, fabricated/incorrect refs, or partial agent failures are present.
- **Determinism check:** Each scenario executes twice; both runs must produce the exact same `content_fingerprint` (SHA-256 over canonical inputs and decision outputs).
- **Evidence-reference audit:** Verifies `independent_challenge.agent_ref_audit.valid == True` on every clean engine output.
- **Safety invariants:** Verifies `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, and `can_self_approve=false` on every scenario.
- **Limitation:** Sample size is `n=14` synthetic scenarios. Precision/recall/F1 reflect **decision-quality gating behavior on synthetic fixtures only**, never real-world cyber-attack detection accuracy.
