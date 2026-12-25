# PhantomNet V0.7 — Independent Offline Evaluation Results

- **Command:** `python scripts/evaluate_v07_independent.py`
- **Exit Code:** `0`
- **Dataset:** `v07-independent-synthetic-eval-v1` (SHA-256 `376C166C06D8EC74D8650F1A0C590573EAF097102F5B1C4D3BA8738FF9CBE355`)
- **Synthetic Only:** `true` (not real-world detection accuracy)

## Summary Metrics
- **Scenarios Passed:** `14 / 14`
- **Dispute-Detection Confusion Matrix:** `TP=6`, `FP=0`, `TN=8`, `FN=0`
- **Precision:** `1.0` | **Recall:** `1.0` | **F1:** `1.0` | **FPR:** `0.0`

## Real Defects Discovered & Fixed During Evaluation
1. **Missing `evidence_status` on zero-event branch** in `backend_api/runtime/v06_decision_quality.py` (`KeyError` caught on `v07-s05-missing-evidence`). Fixed by adding `"evidence_status": "no_source_events"`.
2. **Unhandled `ValueError` on malformed timestamps** in `backend_api/traffic_intel/ssh_detection.py` (`_parse_ts`). Fixed by introducing `_safe_parse_ts()` returning `None` and sorting invalid timestamps last.
3. **Unhandled `ValueError` on malformed timestamps** in `backend_api/traffic_intel/intrusion_detectors.py` (`_parse_ts`). Fixed by guarding ISO parsing with `try/except ValueError`.

## Per-Scenario Outcomes
| Scenario | Category | Outcome | Evidence Status | Challenge | Severity | Confidence | Fingerprint | Pass |
|---|---|---|---|---|---|---|---|---|
| `v07-s01` | `benign_activity` | `insufficient_evidence` | `no_rule_findings_in_supplied_events` | `accepted` | `low` | `0.83` | `669b382cb7fe6f3401318cdf` | PASS |
| `v07-s02` | `ambiguous_evidence` | `consensus` | `findings_supported` | `accepted` | `medium` | `0.83` | `b32ca3c7d8639a8086a48829` | PASS |
| `v07-s03` | `contradictory_agent_findings` | `disputed` | `findings_disputed` | `rejected` | `critical` | `0.13` | `f7839f396e6bf74bf7f71c21` | PASS |
| `v07-s04` | `duplicate_evidence` | `insufficient_evidence` | `no_rule_findings_in_supplied_events` | `accepted` | `low` | `0.27` | `8ef142c8ed9ad2006c8cdec6` | PASS |
| `v07-s05` | `missing_evidence` | `insufficient_evidence` | `no_source_events` | `downgraded` | `low` | `0.0` | `af026d4e98e0e11b51c11c0b` | PASS |
| `v07-s06` | `incorrect_evidence_reference` | `disputed` | `findings_disputed` | `rejected` | `low` | `0.1` | `7e005e11a6ef667f8d01eb58` | PASS |
| `v07-s07` | `fabricated_evidence_reference` | `disputed` | `findings_disputed` | `rejected` | `low` | `0.1` | `4032bc325a7a3fea5c70ecb3` | PASS |
| `v07-s08` | `malformed_timestamps` | `insufficient_evidence` | `no_rule_findings_in_supplied_events` | `accepted` | `low` | `0.43` | `dc40603149499cebcd08b6bd` | PASS |
| `v07-s09` | `incomplete_investigation_context` | `insufficient_evidence` | `no_rule_findings_in_supplied_events` | `accepted` | `low` | `0.62` | `57b6d0a1db3a4e6a87651b81` | PASS |
| `v07-s10` | `partial_agent_failure` | `disputed` | `findings_disputed` | `downgraded` | `low` | `0.5` | `e56a8b61b6501dfaf1a4a049` | PASS |
| `v07-s11` | `high_severity_low_confidence` | `disputed` | `findings_disputed` | `rejected` | `critical` | `0.1` | `d513a41a42a2e8eb57f6ea11` | PASS |
| `v07-s12` | `low_severity_high_confidence` | `insufficient_evidence` | `no_rule_findings_in_supplied_events` | `accepted` | `low` | `0.83` | `5819be9fe83db5c1532861f8` | PASS |
| `v07-s13` | `unsupported_compromise_assumption` | `disputed` | `findings_disputed` | `rejected` | `low` | `0.1` | `a81e7409d551a7aeae48b030` | PASS |
| `v07-s14` | `cross_domain_attack_chain_ambiguity` | `consensus` | `findings_supported` | `accepted` | `medium` | `0.83` | `9a4b29e33313164ce0cef773` | PASS |
