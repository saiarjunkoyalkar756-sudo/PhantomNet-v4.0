# PhantomNet — Evaluation Strategy

**Primary Module:** `backend_api/governance/evaluation_lab.py` (`v1.0.0`, 18 deterministic synthetic scenarios)  
**Secondary Live Engine Test:** `tests/test_ai_defence_engine.py`

## Scenario Coverage
`BUILTIN_LAB_SCENARIOS` covers happy path, missing evidence, conflicting evidence, unsupported hypothesis, false positive, false negative, low confidence, agent failure, duplicate dispatch, interrupted handoff, QA rejection, approval denied, simulated response failure, recovery verification failure, recovery success, cross-run memory provenance, bounded budget, and tenant isolation.

## Latest Computed Metrics (`18` scenarios: `15` positive, `3` negative)
- **TPR (Recall):** `0.9333` (`14/15`)
- **Precision:** `0.9333` (`14/15`)
- **FPR:** `0.3333` (`1/3`)
- **FNR:** `0.0667` (`1/15`)
- **Evidence Accuracy:** `0.8649` (`32/37`)
- **Evidence Completeness:** `0.8293` (`34/41`)
- **Unsupported-Conclusion Rate:** `0.1351` (`5/37`)
- **Workflow Completion Rate:** `0.8889` (`16/18`)
- **QA Verdict Accuracy:** `1.0000` (`18/18`)
- **Approval Gate Compliance:** `1.0000` (`18/18`)
- **Recovery Verification Accuracy:** `1.0000` (`4/4`)
- **Quality Gate:** `PASS` (`gate_failures: []`)

> **Important Distinction:** These deterministic fixture metrics validate **LEVEL 1 (Simulation Complete)** logic and governance invariants. They do **not** represent real-world attack detection accuracy.
