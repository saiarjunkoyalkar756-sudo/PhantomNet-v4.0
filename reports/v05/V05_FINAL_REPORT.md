# PhantomNet V0.5 — Final Acceptance & Release Readiness Report

- **Milestone:** V0.5 (**V0.6 NOT started**)
- **Offline / Local Acceptance Status:** **COMPLETE** *(every required local safe acceptance criterion passed with fresh reproduced evidence; external/deployment-gated items listed below remain explicitly open)*
- **Branch:** `feat/platform-v0.2-polish`
- **Pre-commit HEAD:** `b3c8ecb764d4a2f8bd36a98076e807cb6b219500`
- **Confirmed:** **Not pushed. Not deployed.** Protected files untouched.

---

## 1. Fresh Validation & Regression Results (`task-4597`)

| Check | Exit | Result |
| --- | ---: | --- |
| **V0.5 Synthetic Evaluation (`scripts/evaluate_v05_suite.py`)** | `0` | `TP=4, FP=0, TN=4, FN=0`, `P=1.0, R=1.0, F1=1.0, FPR=0.0`; `chain=true`, `24` nodes (`23` observed / `7` inferred edges), `malformed_timestamp_flagged=true`, `contradictory_claim_rejected_by_qa=true` *(synthetic only — not real-world accuracy)* |
| **Backend V0.5 + Regression (10 files)** | `0` | **`21 passed, 0 failed, 0 skipped, 12 warnings` (`10.15s`)** |
| **Frontend ESLint (`npm run lint`)** | `0` | **`0` errors, `0` warnings** |
| **Frontend Vitest (`npx vitest run --testTimeout=15000`)** | `0` | **`19/19` files, `56/56` tests passed (`13.08s`)** — includes new `V05InvestigationPanels.test.jsx` (`3/3`) |
| **Frontend Vite Build (`npm run build`)** | `0` | **`built in 10.51s` (`3439` modules)** |

---

## 2. Acceptance Matrix

| Criterion | Status | Evidence Source |
| --- | --- | --- |
| Baseline verified (`b3c8ecb`) & protected files intact | **PASS** | `git rev-parse HEAD`, `git status --short` |
| `V05InvestigationPanel.jsx` loading/empty/error/success/risk-vs-conf/graph | **PASS** | `dashboard_frontend/src/components/platform/__tests__/V05InvestigationPanels.test.jsx` |
| `DefenceCorePanel.jsx` degraded partial agent failure & handoffs | **PASS** | `V05InvestigationPanels.test.jsx` |
| `SshIncidentsPanel.jsx` evidence IDs, approval state & simulation label | **PASS** | `V05InvestigationPanels.test.jsx` |
| Offline synthetic evaluation across SSH, web, scan, exfil, chains, benign, bad timestamps, contradictions | **PASS** | `scripts/evaluate_v05_suite.py` |
| Backend V0.5, persistence, restart recovery, tenant isolation, QA, audit & 4 live-adapter spies | **PASS** | `21/21` pytest (`task-4597`) |
| Safety invariants (`enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false`, 4 live adapters disabled) | **PASS** | Verified in evaluation output & pytest suites |
| Live VPS browser deployment / real-world held-out sets / Linux-only tests | **NOT APPLICABLE (local scope) / PENDING OWNER** | Requires deployment approval, fresh independent datasets, or Linux CI |

## 3. Limitations & Next Milestone
- Synthetic evaluation (`8` domain cases + `1` chain + `2` edge cases) is insufficient for probability calibration and does **not** prove real-world detection accuracy.
- Live browser check against EC2 VPS (`13.201.229.229`), fresh independent held-out sets, real-LLM comparison, Linux-only test suite, Stage 4 written monitoring authorization, and Stage 6 lab containment approval remain separate owner-gated steps.
