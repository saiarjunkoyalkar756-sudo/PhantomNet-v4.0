# Current State Audit — PhantomNet Defence Readiness Milestone

- **Date:** 2026-12-26
- **Repository:** `C:\Users\koyal\Downloads\phantomnet\PhantomNet-v4.0`
- **Branch:** `feat/platform-v0.2-polish` (`main` pushed at `c3341f1`, signed tag `v0.1.0` at `184f6a5`)
- **HEAD:** `8c184b9`
- **Scope:** Strictly offline / synthetic / local verification. Zero live sensors, zero live containment, zero VPS modifications.

## Verified Safety Invariants
- `enforcement_enabled = false`
- `enforcement_executed = false`
- `is_simulated = true`
- `can_self_approve = false`
- All 4 live adapters disabled by default in code (verified in `backend_api/soar_engine/*` and `backend_api/correlation_engine/telemetry_replication.py`).

## Verified Baseline vs. Supplied Claims
| Claim | Status | Verification Evidence |
|---|---|---|
| V0.7 independent synthetic eval `14/14` | **VERIFIED** | `python scripts/evaluate_v07_independent.py` → exit `0`, `TP=6, FP=0, TN=8, FN=0` (`synthetic_only: true`) |
| V0.5 multi-domain synthetic eval | **VERIFIED (with invocation caveat)** | `PYTHONPATH=. python scripts/evaluate_v05_suite.py` → exit `0`, `TP=4, FP=0, TN=4, FN=0`. Fails without `PYTHONPATH=.` (`ModuleNotFoundError: backend_api`). |
| Tunneled dashboard `http://127.0.0.1:3000` (5 views HTTP `200`) | **OBSERVED READ-ONLY** | Prior browser verification returned `200 OK` across `/overview`, `/investigations`, `/evidence`, `/defence-readiness`, `/providers`. |
| Local LLM endpoint configured | **NOT SET LOCALLY** | All 7 local env vars (`PHANTOMNET_AI_*`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, `PHANTOMNET_ACCOUNT_TOKEN_HMAC_KEY`) are `UNSET`. |
| Auto-auth on `/login` | **NEEDS DEPLOYMENT CHECK** | Current `dashboard_frontend/src/pages/Login.jsx` has no auto-login effect; VPS `127.0.0.1:3000` did auto-authenticate via `POST /api/auth/token [200]`. |
| Real-world detection accuracy | **NOT ESTABLISHED** | Only synthetic/offline evaluations exist. |
| Real-LLM accuracy & cost | **NOT_OPERATIONALLY_VERIFIED** | No local credentials configured. |

## Protected Files (Untouched & Unstaged)
`backend_api/shared/database.py`, `main.py`, `tests/test_studio_phase5.py`, `backend_api/alembic/versions/a7b8c9d0e1f2_add_exploration_graph.py`, `backend_api/exploration_graph_service/`, `docs/PHASE_U_*`, `files.txt`, `m`.
