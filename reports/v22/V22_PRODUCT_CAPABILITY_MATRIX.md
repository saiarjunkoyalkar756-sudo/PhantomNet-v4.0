# PhantomNet V2.2 — Product Capability Matrix

Classifications: `1=Implemented & tested`, `2=Implemented, incompletely tested`, `3=Partially implemented`, `4=UI-only/placeholder`, `5=Simulation-only`, `6=Documentation-only`, `7=Missing`, `8=Not independently verified`.

| Capability | Class | Evidence & Real-World Gap |
|---|---|---|
| Offline raw-log parsing (SSH, `pfirewall`, Zeek JSON, web) | `1` | `unified_pipeline.py` + `test_v21_unified_pipeline.py` |
| Deterministic deduplication & HMAC `account_token` | `1` | `unified_pipeline.py`, `ssh_detection.py` |
| Deterministic SSH, web, scan, exfil, attack-chain rules | `2` | Tested on synthetic fixtures (`n=14`/`n=8`), **not** real noisy telemetry |
| 9-agent orchestration (`defence_core.py`) | `1` (det.) / `8` (LLM) | Deterministic mode tested; real-LLM mode unverified |
| Evidence completeness, claim traceability, ref audit | `1` | `v06_decision_quality.py` + V0.7/V1.2 tests |
| Append-only lifecycle (`open→investigating→reviewed→closed` + reopen) | `1` | `test_v13_lifecycle_governance.py` |
| Analyst notes & copilot decisions (accept/challenge/reject) | `1` | `test_v12_intelligence_quality.py`, `test_v14_analyst_copilot.py` |
| Investigation prioritization & scoped historical memory | `1` | `test_v15_orchestration.py` |
| Cross-domain URL context across 5 workspaces | `1` | `investigationContext.js` + Vitest `69/69` |
| RBAC (`39/39` routes guarded) & tenant isolation | `1` | SQLite tests pass; Postgres load test unverified (`8`) |
| HMAC audit chain & pinned checkpoint | `1` (local) / `7` (KMS) | Works locally; external KMS / immutable off-host sink missing |
| Governed response (`propose→approve→simulate→verify→rollback`) | `5` | Simulation only; 4 live adapters disabled & spied uncalled |
| Continuous live telemetry / sensor ingestion | `3` / `7` | `shadow_ingestor.py` fail-closed; live deployment missing |
| External threat-intel feeds / CVE enrichment | `7` | Not implemented |
| Real-LLM vs. single-agent comparative benchmark | `8` | No local LLM API key configured |
| Linux CI verification of Linux-only tests | `8` | 7 environmental failures + 3 uncollectable files on Windows |
| EC2 VPS deployment & live browser verification (V0.4–V2.1) | `8` | Local commits not pushed or deployed |
| Real-world blocking / isolation / active response | `5` (disabled) | `enforcement_enabled=false` by design |
