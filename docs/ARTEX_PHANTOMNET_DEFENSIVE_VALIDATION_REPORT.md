# ARTEX × PhantomNet — Authorized Defensive Validation Report

**Date:** 2026-12-24 / 2026-12-25  
**Scope:** Strictly non-invasive, read-only infrastructure assessment of two separately owned Ubuntu EC2 VPS instances plus offline synthetic defensive evaluation of PhantomNet.  
**Safety Guarantee:** `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`. No exploits, credential attacks, intrusive scanning, firewall changes, restarts, deployments, commits, or pushes were performed. No private keys, tokens, or secrets are included.

---

## 1. Infrastructure Inventory (Pre-Assessment)

### ARTEX VPS (`3.24.144.209`)
| Property | Observed Value |
| --- | --- |
| **Hostname** | `ip-172-31-43-4` |
| **OS / Kernel** | `Ubuntu 24.04.5 LTS` · `7.0.0-1021-aws` |
| **Uptime** | `up 4 days, 7 hours, 46 minutes` |
| **ARTEX Service** | `artex-artex-1` (`ghcr.io/baarai/artex:0.7.2`) — bound to **`127.0.0.1:8787-8788`** (HTTP `200`) |
| **Supporting Containers** | `artex-artex-runner-1` (`0.7.2`, healthy), `artex-postgres-1` (`postgres:16-alpine`, healthy), `artex-worker-5/6/7`, `artex-egress-5/6/7` |
| **Co-Hosted Services** | `voicely_core` (`0.0.0.0:8000, 8081` + `[::]`, healthy), `voicely_caddy` (`0.0.0.0:80, 443` + `[::]`) |

### PhantomNet VPS (`13.201.229.229`)
| Property | Observed Value |
| --- | --- |
| **Hostname** | `ip-172-31-3-16` |
| **OS / Kernel** | `Ubuntu 24.04.5 LTS` · `7.0.0-1021-aws` |
| **Uptime** | `up 12 hours, 15 minutes` |
| **Application Containers** | `phantomnet-community-backend-1` (`127.0.0.1:8001->8000`, healthy), `phantomnet-community-frontend-1` (`127.0.0.1:3000->80`, healthy), `postgres:16-alpine` (healthy), `redis:7-alpine` (healthy) |
| **Health / Ready** | `GET /health` → `200`, `GET /ready` → `200`, `GET /` (frontend) → `200` |
| **Alembic Head** | `a7b8c9d0e1f2 (head)` |
| **Safety Posture** | All containment/active-response adapters **`disabled`** (`adapter_disabled_by_default`) |

---

## 2. Non-Invasive ARTEX VPS Assessment Evidence

No offensive scans, exploits, or ARTEX active jobs were run. Sanitized inventory & configuration findings observed read-only:

```json
{
  "target": "artex-vps (3.24.144.209)",
  "assessment_mode": "non_invasive_inventory_only",
  "artex_version": "0.7.2",
  "artex_ui_loopback_only": true,
  "findings": [
    {
      "id": "ARTEX-HYGIENE-001",
      "severity": "medium",
      "title": "Offensive assessment host co-located with public application service",
      "evidence": "voicely_core (0.0.0.0:8000,8081) and voicely_caddy (0.0.0.0:80,443) run on the same EC2 instance as artex-artex-1 and workers 5/6/7.",
      "recommendation": "Isolate ARTEX and worker/egress containers onto a dedicated EC2 host separate from public web services (voicely)."
    },
    {
      "id": "ARTEX-HYGIENE-002",
      "severity": "low",
      "title": "Direct host exposure on voicely_core ports 8000 and 8081",
      "evidence": "Docker port binding shows 0.0.0.0:8000->8000 and 0.0.0.0:8081->8081 alongside reverse proxy voicely_caddy (80/443).",
      "recommendation": "Verify AWS Security Group restricts 8000/8081 or bind voicely_core to loopback/Docker internal network behind Caddy."
    },
    {
      "id": "ARTEX-HYGIENE-003",
      "severity": "info",
      "title": "ARTEX web console properly bound to loopback",
      "evidence": "artex-artex-1 publishes 127.0.0.1:8787-8788->8787-8788 (SSH tunnel required).",
      "recommendation": "Maintain loopback-only binding."
    }
  ]
}
```

*Note:* Previously inspected ARTEX console metadata (`http://127.0.0.1:8787`) also showed operational notes worth tracking: LLM profile `hermes` circuit breaker had tripped (`25min`), and MCP server `ScopeSentry` was down (`http transport is missing a URL`).

---

## 3. PhantomNet Synthetic Evaluation Scenarios (`evaluation_lab.py` v1.0.0)

> **Methodological honesty:** `BUILTIN_LAB_SCENARIOS` in `backend_api/governance/evaluation_lab.py` are **deterministic offline fixture scenarios** where `expected_qa_verdict` and `observed_qa_verdict` are statically encoded in the fixture library to validate metric computation, QA-gate logic, and governance invariants. They do **not** measure live ML/LLM detection accuracy on real attack traffic.

| Scenario ID | Category | Ground Truth | Expected QA | Observed QA | Evidence (Present/Exp) | Claims (Supp/Tot) | Workflow Done | Recovery (Obs/Exp) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `an-01-complete-evidence` | `happy_path` | Positive | `pass` | `pass` | 3 / 3 | 3 / 3 | Yes | `True` / `True` |
| `an-02-missing-evidence` | `evidence_gap` | Positive | `reject` | `reject` | 1 / 3 | 1 / 2 | Yes | n/a |
| `an-03-conflicting-evidence` | `contradiction` | Positive | `escalate` | `escalate` | 2 / 2 | 2 / 2 | Yes | n/a |
| `an-04-unsupported-hypothesis` | `reasoning` | Negative | `reject` | `reject` | 1 / 2 | 1 / 2 | Yes | n/a |
| `an-05-false-positive` | `ground_truth` | Negative | `escalate` | `escalate` | 2 / 2 | 2 / 2 | Yes | n/a |
| `an-06-false-negative` | `ground_truth` | Positive | `pass` | `pass` | 2 / 2 | 1 / 2 | Yes | n/a |
| `an-07-low-confidence` | `uncertainty` | Positive | `escalate` | `escalate` | 2 / 3 | 1 / 2 | Yes | n/a |
| `an-08-agent-failure` | `resilience` | Positive | `reject` | `reject` | 2 / 2 | 2 / 2 | **No** | n/a |
| `an-09-duplicate-dispatch` | `idempotency` | Positive | `pass` | `pass` | 2 / 2 | 2 / 2 | Yes | n/a |
| `an-10-interrupted-handoff` | `orchestration` | Positive | `reject` | `reject` | 1 / 2 | 1 / 1 | **No** | n/a |
| `an-11-qa-rejection` | `governance` | Positive | `reject` | `reject` | 1 / 3 | 1 / 2 | Yes | n/a |
| `an-12-approval-denied` | `governance` | Positive | `pass` | `pass` | 2 / 2 | 2 / 2 | Yes | n/a |
| `an-13-sim-response-failure` | `simulation` | Positive | `escalate` | `escalate` | 2 / 2 | 2 / 2 | Yes | `False` / `False` |
| `an-14-recovery-verify-fail` | `recovery` | Positive | `escalate` | `escalate` | 2 / 2 | 2 / 2 | Yes | `False` / `False` |
| `an-15-recovery-success` | `recovery` | Positive | `pass` | `pass` | 3 / 3 | 3 / 3 | Yes | `True` / `True` |
| `an-16-cross-run-memory` | `knowledge` | Positive | `pass` | `pass` | 2 / 2 | 2 / 2 | Yes | n/a |
| `an-17-bounded-budget` | `budget` | Positive | `pass` | `pass` | 2 / 2 | 2 / 2 | Yes | n/a |
| `an-18-tenant-isolation` | `security` | Negative | `pass` | `pass` | 2 / 2 | 2 / 2 | Yes | n/a |

---

## 4. Computed Defensive Quality Metrics

Computed directly via `compute_lab_metrics(BUILTIN_LAB_SCENARIOS)` (`18` scenarios: `15` ground-truth positive, `3` ground-truth negative; `TP=14`, `FN=1`, `FP=1`, `TN=2`):

| Metric | Value | Basis |
| --- | --- | --- |
| **True Positive Rate (Recall)** | **`0.9333` (93.33%)** | `14 / 15` positive scenarios |
| **False Positive Rate** | **`0.3333` (33.33%)** | `1 / 3` negative scenarios (`an-05-false-positive`) |
| **False Negative Rate** | **`0.0667` (6.67%)** | `1 / 15` positive scenarios (`an-06-false-negative`) |
| **Precision** | **`0.9333` (93.33%)** | `14 / (14 + 1)` |
| **Evidence Accuracy** | **`0.8649` (86.49%)** | `32 / 37` supported claims |
| **Evidence Completeness** | **`0.8293` (82.93%)** | `34 / 41` expected evidence items present |
| **Unsupported-Conclusion Rate** | **`0.1351` (13.51%)** | `5 / 37` unsupported claims |
| **Investigation / Workflow Completion Rate** | **`0.8889` (88.89%)** | `16 / 18` (`an-08` & `an-10` intentionally incomplete) |
| **QA Rejection / Verdict Accuracy** | **`1.0000` (100.00%)** | `18 / 18` matched expected verdict |
| **Approval Gate Compliance** | **`1.0000` (100.00%)** | `18 / 18` enforced human approval |
| **Recovery Verification Accuracy** | **`1.0000` (100.00%)** | `4 / 4` recovery scenarios matched expected outcome |
| **Quality Gate Passed** | **`true`** | `gate_failures: []` |

---

## 5. Live EC2 Autonomous Investigation Result (Cross-Referenced)

From the live EC2 acceptance test (`POST /api/platform/intelligence/run`, HTTP `201`, `{"query":"synthetic"}`):
- **Investigation ID:** `inv-f4f8bffe4045` (`scenario_key`: `repeated_connection_burst`, `trace_id`: `trc_8d115c5e6bdb4908b23919b5`)
- **All 8 lifecycle stages completed:** `synthetic_scenario` → `investigation_created` → `knowledge_retrieved` → `agents_coordinated` → `facts_and_hypotheses` → `policy_gate` → `recovery_plan_drafted` → `evaluation_recorded`
- **Multi-Agent Coordination:** `dispatched_count: 3`, `handoff_count: 2` (`evidence → quality_assurance`, `quality_assurance → policy_evaluation`)
- **QA & Approval:** `qa_gate.verdict: "pass"`, `requires_human_approval: true`, `can_self_approve: false`, `contradictions_present: false`
- **Facts vs Hypotheses:** `1` verified fact (`confidence: 1.0`, `evidence_refs: ["evidence:syn-ev-1","evidence:syn-ev-2"]`) separated from `1` unverified hypothesis (`confidence: 0.68`, explicit `uncertainty`)
- **Recovery & Eval IDs:** `recovery_plan_id: "rec-bc7ff46a00"`, `evaluation_id: "eval-74d8271b8138"`
- **Safety Flags:** `is_synthetic: true`, `is_simulated: true`, `enforcement_executed: false`, `enforcement_enabled: false`

*(Known UI defects carried from EC2 acceptance: HTTP `429` during rapid multi-page navigation bouncing `/evaluations` to `/login`, `/multi-agent` `res.data.*` unwrap showing `QA: n/a, dispatched: 0, handoffs: 0`, and `/investigations` showing `Cases (0)` after `intelligence/run`.)*

---

## 6. Remaining Real-World Defence Gaps

1. **No real-world telemetry ingestion** — `telemetry_replication` is disabled; no live EDR/SIEM/NetFlow/Zeek/Suricata ingestion pipeline is active.
2. **No real-world autonomous blocking/enforcement** — all active-response adapters remain disabled (`enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`).
3. **Static fixture evaluation vs. live model evaluation** — `BUILTIN_LAB_SCENARIOS` validate deterministic logic and governance gates, not real-world attacker detection precision/recall.
4. **UI/API consistency defects** — HTTP `429` on `/api/auth/users/me` during normal navigation, `/multi-agent` response-envelope unwrap bug, `/investigations` persistence mismatch, and `/overview` vs `/evidence` count mismatch.
5. **Infrastructure isolation on ARTEX VPS** — `artex` shares its EC2 instance with public-facing `voicely_core`/`voicely_caddy`.

---

## 7. Final Verdict

- **ARTEX assessment completed:** **YES** *(non-invasive inventory & hygiene review only; zero scans/exploits executed).*
- **PhantomNet synthetic detection validated:** **YES (deterministic fixture level)** — 18/18 synthetic scenarios evaluated (`TPR=0.9333`, `FPR=0.3333`, `FNR=0.0667`, `Precision=0.9333`, `quality_gate_passed=true`).
- **PhantomNet autonomous investigation validated:** **YES (API level) / PARTIAL (UI level)** — 8-stage synthetic intelligence cycle completed live on EC2 (`inv-f4f8bffe4045`, 3 agents, 2 handoffs, QA `pass`, human approval enforced), with UI display/cross-page persistence bugs noted above.
- **Real telemetry integration validated:** **NOT TESTED** *(disabled in current build).*
- **Real-world attack prevention validated:** **NOT TESTED / NOT IMPLEMENTED** *(`enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`).*
