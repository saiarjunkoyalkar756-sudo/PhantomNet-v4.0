# PhantomNet V2.3 — Acceptance Matrix

| Gate | Status | Evidence |
|---|---|---|
| `POST /replay` unified raw multi-source integration (`lines_by_source`) | PASS | `tests/test_v23_core_integration.py` (4 formats, dupes, malformed, HMAC) |
| Empty replay rejected (`422`) | PASS | `tests/test_v23_core_integration.py` |
| End-to-end replay → 9-agent analysis → orchestration → memory | PASS | `tests/test_v23_core_integration.py` |
| Strict tenant isolation (`0` / `404`) | PASS | `tests/test_v23_core_integration.py` |
| Orchestration queue & memory UI integrated in existing hub | PASS | Vitest `23/23` (`69/69`), ESLint `0/0`, Vite build `16.18s` |
| Safety invariants preserved | PASS | `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false` |
