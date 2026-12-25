# PhantomNet V0.5 — Contradiction Analysis & Explainable Risk

- `analyze_contradictions_and_false_positives()` surfaces:
  - `qa_rejected_claim` (high)
  - `prompt_injection_observed` (medium)
  - `failures_without_success` (no compromise claimed)
  - `single_event_web_probe` (indicator only, needs corroboration)
  - `spray_blind_spot` (missing `account_token` HMAC key)
- `build_risk_explanation()` separates `risk_tier`, `risk_score`, `confidence`, `evidence_completeness`, human-readable `risk_factors`, and explicit `uncertainty_notes`.
