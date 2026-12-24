# PhantomNet Phase Z — Defence Evaluation Dashboard UI

## Status
**LOCAL ACCEPTANCE PASS** (simulation-only, zero new migrations).

## Delivered
- **Page:** `dashboard_frontend/src/pages/EvaluationsDashboardPage.jsx` at route `/evaluations` (linked in `Sidebar.jsx` under `Review & Platform`).
- **API helpers:** `fetchGovernanceEvaluationsApi`, `runGovernanceEvaluationApi`, `fetchIntegrationContractsApi` in `platform.service.js` backed directly by Phase V2/V3 endpoints (`/api/platform/governance/evaluations`, `/run`, `/integrations/contracts`).
- **Capabilities:**
  - Displays latest synthetic metrics (`decision_accuracy`, `precision`, `recall`, `policy_compliance`, `human_approval_compliance`).
  - Runs and persists new synthetic evaluations with explicit `enforcement_executed=false` indicator.
  - Exportable JSON report download.
  - Integration contracts matrix explicitly showing `enforcement_enabled=false`.
- **Tests:** `dashboard_frontend/src/pages/__tests__/EvaluationsDashboardPage.test.jsx` + `tests/test_phase_v_evaluation.py`.

## Honest Limitation
Synthetic evaluation metrics measure deterministic rule/policy behaviour over labelled synthetic scenarios only — they do NOT prove real-world attack prevention.
