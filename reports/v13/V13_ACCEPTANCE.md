# PhantomNet V1.3 — Acceptance Matrix

| Gate | Status | Evidence |
|---|---|---|
| Lifecycle transitions (`open → investigating → reviewed → closed`) | PASS | `tests/test_v13_lifecycle_governance.py` |
| Explicit reopen (`closed → investigating`) without overwriting history | PASS | `revision_count=4`, `is_reopen=True`, prior `closed` record retained |
| Review outcomes (`confirmed`, `disputed`, `inconclusive`, `false_positive`) | PASS | Required on `reviewed`/`closed`; `422` when missing |
| Evidence-linked closure summary required on close | PASS | `422` when missing |
| Analyst handoff / ownership tracking | PASS | `owner` updated & persisted across restart |
| Restart persistence & tenant isolation | PASS | File-backed SQLite reload & `404` cross-tenant |
| UI integration (`ReportLifecyclePanel` inside `UnifiedInvestigationHub`) | PASS | Vitest `23/23` (`69/69`), ESLint `0/0`, Vite build `12.04s` |
| Safety invariants unchanged | PASS | `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false` |
