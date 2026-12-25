# PhantomNet V1.5 — Acceptance Matrix

| Gate | Status | Evidence |
|---|---|---|
| Unified orchestration queue (`GET /v06/orchestration`) | PASS | Ranks disputed critical investigating (`p1`) above open low |
| Explainable prioritization (`priority_score`, `priority_tier`, `priority_reasons`) | PASS | `tests/test_v15_orchestration.py` |
| Tenant-scoped intelligence memory (`GET /v06/reports/{id}/memory`) | PASS | Matches shared provenance, flags `historical_only=True, is_current_fact=False` |
| End-to-end workflow (events → report → note → copilot → lifecycle → priority → memory) | PASS | `tests/test_v15_orchestration.py` |
| Strict tenant isolation (`0` leaks / `404`) | PASS | `tests/test_v15_orchestration.py` |
| Safety invariants unchanged | PASS | `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false` |
