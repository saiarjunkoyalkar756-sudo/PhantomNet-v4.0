# PhantomNet V1.2 — Acceptance Matrix

| Gate | Status | Evidence |
|---|---|---|
| Structured `evidence_completeness` (`0.0..1.0`) | PASS | `tests/test_v12_intelligence_quality.py` |
| `correlation_explanations` & `claim_traceability` | PASS | `tests/test_v12_intelligence_quality.py` |
| `confidence_calibration` disclosure | PASS | `calibrated_on_real_telemetry=False` disclosed in report & UI |
| Persisted analyst review notes (`needs_review`/`verified_offline`/`false_positive`/`escalated`) | PASS | `POST`/`GET /v06/reports/{report_id}/notes`, restart persistence & tenant isolation verified |
| `AnalystReviewNotes` integrated in `UnifiedInvestigationHub` | PASS | Vitest `23/23` (`69/69` tests), ESLint `0/0`, Vite build `10.88s` |
| Safety invariants unchanged | PASS | `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false` |
