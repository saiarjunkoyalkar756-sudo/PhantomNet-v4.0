# PhantomNet V0.9 — Acceptance Matrix

| Criterion | Status | Evidence |
|---|---|---|
| Baseline & V0.8 preserved | PASS | Started at `8ffc0b5573aee5dc1f6b54812bf616d365abd14f`; V0.8 reports & protected files untouched |
| Complete offline investigation journey | PASS | `UnifiedInvestigationHub.jsx` + `InvestigationsWorkspacePage.jsx` + `EvidenceExplorerPage.jsx` |
| V0.5/V0.6 pagination parity & validation | PASS | `tests/test_v09_acceptance.py` (`limit`/`offset`, `422` on `-1`, tenant isolation, restart persistence) |
| Keyboard navigation & ARIA compliance | PASS | `ArrowRight`/`ArrowLeft`/`Home`/`End`, `tabpanel`, `aria-live="polite"`, verified in Vitest |
| Large evidence list filtering & pagination | PASS | `useMemo` filter + `25`/page pagination, verified on `30`-event fixture in Vitest |
| Backend, lint, Vitest, build, eval all pass | PASS | pytest `26/26`, eval `14/14`, ESLint `0/0`, Vitest `63/63`, Vite build `13.39s` |
| Safety invariants preserved | PASS | `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false` |
| Real-LLM benchmark & live EC2 browser check | UNVERIFIED | No local LLM key; local commits not deployed |
