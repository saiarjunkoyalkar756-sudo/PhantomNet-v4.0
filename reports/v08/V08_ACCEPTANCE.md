# PhantomNet V0.8 — Acceptance Matrix

| Criterion | Status | Evidence |
|---|---|---|
| Investigation journey coherent end to end | PASS | `UnifiedInvestigationHub.jsx` mounted inside `InvestigationsWorkspacePage.jsx` |
| Existing modules integrated without redundant implementations | PASS | Reuses `fetchV06ReportsApi`, `fetchV05ReportsApi`, `runV06AnalysisApi`; zero new DB migrations or backend routes |
| Evidence traceable | PASS | `EvidenceExplorerPage.jsx` detail drawer (`evidence_id`, observed/inferred, timestamp quality) + hub Evidence & Timeline tab |
| Agent contributions understandable | PASS | `Agent Activity (9)` tab distinguishes execution status from conclusion validity |
| Disagreement & uncertainty visible | PASS | `Degraded / Disputed` badge, `agent_disagreements`, `cannot_conclude`, `QA & Challenges` tab |
| Historical investigations accessible | PASS | Historical report selector in `UnifiedInvestigationHub.jsx` |
| Frontend uses actual API data | PASS | Zero hardcoded success fixtures |
| Backend & frontend regression suites pass | PASS | pytest `25/25`, ESLint `0/0`, Vitest `62/62`, Vite build `11.08s` |
| Safety invariants unchanged | PASS | `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false` |
| Live EC2 VPS browser verification | NOT VERIFIED | Local commits not deployed; requires owner approval |
