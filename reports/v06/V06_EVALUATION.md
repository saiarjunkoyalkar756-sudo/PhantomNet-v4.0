# PhantomNet V0.6 — Evaluation

Verified via `tests/test_v06_decision_quality.py` and `V06DecisionQualityPanel.test.jsx`:
- Duplicate & missing evidence detection.
- Disagreement, fabricated evidence ref rejection, and partial agent failure (`dns_fail`) yielding `outcome="disputed"`, `challenge_status="rejected"`, `severity="critical"`, `confidence < 0.6`.
- Insufficient evidence (`0` events) yielding `outcome="insufficient_evidence"`, `weighted_confidence=0.0`.
- Restart persistence & tenant isolation verified via file-backed SQLite.
- Synthetic only — does **not** represent real-world detection accuracy.
