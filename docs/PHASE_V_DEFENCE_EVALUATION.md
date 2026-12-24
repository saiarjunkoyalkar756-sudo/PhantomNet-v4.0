# Phase V — Synthetic Defence Evaluation Framework

> **Disclaimer:** Every metric in `backend_api/governance/evaluation.py` is computed strictly over **labelled synthetic fixtures** (`is_synthetic=true`, `is_simulated=true`, `enforcement_executed=false`). It does **NOT** measure real-world attack detection or prevention.

## Implemented Metrics
- Confusion matrix (`tp`, `fp`, `tn`, `fn`)
- Precision & recall
- False-positive rate (`false_positive_rate`)
- Decision accuracy (`decision_accuracy`)
- Evidence completeness (`evidence_completeness`)
- Policy & human-approval compliance (`policy_compliance`, `human_approval_compliance`)
- Confidence calibration MAE (`confidence_calibration_mae`)

## API Endpoints (Tenant-Scoped)
- `GET /api/platform/governance/evaluations` — historical runs
- `POST /api/platform/governance/evaluations/run` — runs deterministic benchmark, persists to `GraphNodeRow` (`graph_scope="evaluation"`), emits append-only `governance.evaluation_completed` audit event
- `GET /api/platform/governance/integrations/contracts` — exposes versioned integration contracts (`mode="simulation_only"`, `live_enforcement_available=false`)
