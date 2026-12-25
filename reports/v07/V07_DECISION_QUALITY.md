# PhantomNet V0.7 — Decision Quality & Explainability Report

## Explainability Enhancements
- **`consensus.evidence_status`:** Distinguishes `"no_source_events"`, `"no_rule_findings_in_supplied_events"`, `"findings_supported"`, and `"findings_disputed"` while preserving the existing `consensus.outcome` contract.
- **`risk_intelligence.risk_confidence_explanation`:** Explicitly explains *why* severity and confidence diverge (e.g., `critical` severity paired with `0.10–0.13` confidence due to QA rejection, vs. `low` severity paired with `0.83` confidence on multi-source synthetic benign traffic).
- **`cannot_conclude`:** Explicitly enumerates what the engine cannot claim given current evidence (no real-world accuracy, no live containment authority, single-source corroboration limits, malformed timestamp ordering limits, rejected claims, partial agent failure gaps).
- **`evaluation_limitations`:** Attached directly to every persisted report.
- **Evidence traceability lists:** `duplicate_event_id_list`, `missing_timestamp_event_ids`, `malformed_timestamp_event_ids`, and `independent_challenge.agent_ref_audit`.

## Measured Decision-Quality Indicators (`v07-independent-synthetic-eval-v1`)
1. Evidence-reference validity: `14/14` clean engine outputs passed direct `agent_ref_audit`.
2. Unsupported-claim rejection: `100%` of injected bad claims (`v07-s03`, `v07-s06`, `v07-s07`, `v07-s11`, `v07-s13`) rejected (`challenge_status="rejected"`).
3. Contradiction identification: `v07-s03` flagged `disputed` / `rejected`.
4. Duplicate-evidence handling: `v07-s04` detected duplicate ID and lowered confidence to `0.27`.
5. Observed-vs-inferred distinction: Preserved across graph edges and report `observed_facts` / `inferences` / `hypotheses`.
6. Consensus & disagreement correctness: `TP=6, FP=0, TN=8, FN=0` on dispute detection (`synthetic_only: true`).
7. Insufficient-evidence handling: `v07-s05` (`0` events) produced `no_source_events`, `weighted_confidence=0.0`.
8. Risk-vs-confidence separation: `v07-s11` (`critical` / `0.1`) and `v07-s12` (`low` / `0.83`) clearly separated and explained.
9. Partial-failure resilience: `v07-s10` isolated `dns_intelligence` failure and produced `disputed` / `downgraded`.
10. Investigation report consistency: `14/14` identical `content_fingerprint` across repeated runs.
