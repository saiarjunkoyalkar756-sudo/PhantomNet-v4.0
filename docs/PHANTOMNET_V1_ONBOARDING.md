# PhantomNet V1.0 (Release Candidate) — Onboarding Guide

## Scope & Safety Posture
PhantomNet V1.0 RC is an **offline, simulation-first AI cyber-defence investigation platform**.
Hard-coded invariants across all V0.4–V1.0 RC paths:
- `enforcement_enabled=false`
- `enforcement_executed=false`
- `is_simulated=true`
- `can_self_approve=false`
- All 4 live adapters/transports (`endpoint_containment`, `aws_security_group_containment`, `wazuh_active_response`, `telemetry_replication`) remain disabled.

## Local Quickstart (Offline / Synthetic)
### 1. Backend tests & independent evaluation
```powershell
cd PhantomNet-v4.0
pytest tests/test_v09_acceptance.py tests/test_v07_trust_reliability.py tests/test_v06_decision_quality.py tests/test_v05_investigation_engine.py tests/test_v042_integration_acceptance.py tests/test_v04_unified_defence_core.py tests/test_governance_invariants.py -q
python scripts/evaluate_v07_independent.py
```

### 2. Frontend checks & production build
```powershell
cd PhantomNet-v4.0/dashboard_frontend
npm run lint
npx vitest run --testTimeout=15000
npm run build
```

## Core Operator Workflow (Offline)
1. **Traffic Intelligence:** Seed synthetic fixtures or replay sanitized offline JSONL logs (`POST /api/platform/traffic-intelligence/replay`).
2. **Investigation Workspace (`/investigations`):** Use the **Unified Investigation Hub** to run offline analysis and inspect:
   - **Overview & Report:** separated severity vs. confidence, consensus/disputed outcome, `content_fingerprint`, `cannot_conclude`.
   - **Evidence & Timeline:** searchable, paginated (`25`/page) chronological view with timestamp validity badges.
   - **Agent Activity (9):** execution status vs. conclusion validity across all 9 specialist agents.
   - **QA & Challenges:** rejected/downgraded claims and consensus rationale.
3. **Evidence Explorer (`/evidence`):** Inspect individual `evidence_id`, observed/inferred classification, timestamp quality, provenance, and relationship graph.
4. **Defence Readiness:** Review SSH incidents, defence-core runs, V0.5 D3 evidence graph, and V0.6/V0.7 decision-quality panels.
