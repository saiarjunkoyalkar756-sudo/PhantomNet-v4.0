# Detection Quality & Independent Evaluation

> **Scope disclaimer:** All metrics below come strictly from **offline synthetic fixtures**. They **do not** establish real-world detection accuracy, live false-positive rates, or operational attack prevention.

## 1. V0.7 Independent Synthetic Evaluation (`evaluate_v07_independent.py`)
- **Command:** `python scripts/evaluate_v07_independent.py` (exit `0`)
- **Dataset:** `v07-independent-synthetic-eval-v1` (SHA-256: `376C166C06D8EC74D8650F1A0C590573EAF097102F5B1C4D3BA8738FF9CBE355`, `synthetic_only: true`)
- **Scenarios:** `14/14` passed

| Metric | Value |
|---|---|
| True Positives (TP) | `6` |
| False Positives (FP) | `0` |
| True Negatives (TN) | `8` |
| False Negatives (FN) | `0` |
| Precision | `1.0` |
| Recall | `1.0` |
| F1 | `1.0` |
| False-Positive Rate (FPR) | `0.0` |

### Category Coverage (V0.7)
- `benign_activity`: `insufficient_evidence` (accepted, low severity, `0.83` confidence)
- `ambiguous_evidence`: `consensus` (accepted, medium severity, `0.83` confidence)
- `contradictory_agent_findings`: `disputed` (rejected, critical severity, `0.13` confidence)
- `duplicate_evidence`: flagged, low confidence (`0.27`)
- `missing_evidence`: `no_source_events` (downgraded, `0.0` confidence)
- `incorrect_evidence_reference` & `fabricated_evidence_reference`: both `disputed` / `rejected` (`0.1` confidence)
- `malformed_timestamps` & `incomplete_investigation_context`: flagged explicitly
- `partial_agent_failure`: `disputed` / `downgraded` (`0.5` confidence)
- `high_severity_low_confidence`: `critical` severity cleanly separated from `0.1` confidence
- `low_severity_high_confidence`: `low` severity cleanly separated from `0.83` confidence
- `unsupported_compromise_assumption`: `disputed` / `rejected` (`0.1` confidence)
- `cross_domain_attack_chain_ambiguity`: `consensus` (medium severity, `0.83` confidence)

## 2. V0.5 Multi-Domain Synthetic Suite (`evaluate_v05_suite.py`)
- **Command:** `PYTHONPATH=. python scripts/evaluate_v05_suite.py` (exit `0`)
- **Defect found:** Running without `PYTHONPATH=.` fails with `ModuleNotFoundError: No module named 'backend_api'`.
- **Confusion Matrix:** `TP=4, FP=0, TN=4, FN=0` (`precision=1.0, recall=1.0, f1=1.0, fpr=0.0`)
- **Domain Coverage:** `ssh_bruteforce_success` (`TP`), `ssh_benign_typo` (`TN`), `web_traversal` (`TP`), `web_benign` (`TN`), `port_scan` (`TP`), `port_scan_benign` (`TN`), `exfil_burst` (`TP`), `exfil_benign` (`TN`).
- **Attack-Chain Reconstruction:** Reconstructed 3 stages (`credential_access`, `exfiltration`, `reconnaissance`) across `16` events, `24` graph nodes, `23` observed edges, `7` inferred edges.
- **Safety Flags Verified:** `malformed_timestamp_flagged=true`, `contradictory_claim_rejected_by_qa=true`, `enforcement_enabled=false`, `enforcement_executed=false`.

## 3. Limitations & Unsupported Scenarios
- Small sample sizes (`14` V0.7 scenarios + `8` V0.5 domain cases) cannot calibrate probability/confidence scores or generalize to noisy production networks.
- Confidence scores are deterministic heuristics, not empirically calibrated probabilities.
- Zero live telemetry, zero adversarial evasion datasets, and zero real-world benign-traffic background noise have been tested.
