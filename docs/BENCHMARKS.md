# PhantomNet Benchmarks & Evaluation Receipts

> **Public claims rule (Blueprint §10.1–10.2):** Every number published here names the exact script, workload, environment, and scope. Synthetic evaluation results **do not** prove real-world detection accuracy or operational attack prevention.

## 1. Committed Benchmark & Evaluation Harnesses

| Harness | Command | What It Measures | Scope |
|---|---|---|---|
| V0.7 independent synthetic eval | `python3 scripts/evaluate_v07_independent.py` | Evidence-reference validity, contradiction handling, timestamp quality, `cannot_conclude` accuracy | Offline, `synthetic_only: true` (`tests/fixtures/v07_independent_eval_set.json`) |
| Canonical SOC benchmark | `python3 scripts/benchmark_canonical_soc.py` | Ingestion → detection → alert → simulated governed response timing | Temporary SQLite DB, simulated adapter |
| Resilience stress runner | `python3 scripts/run_resilience_stress.py --events 500` | Idempotency & detection/alert invariants under synthetic load | 500 synthetic BAS-marked events, no live execution |
| Wazuh governed dry-run | `python3 scripts/run_wazuh_governed_response_dry_run.py` | Approval, signed receipt, release & HMAC audit-chain verification | Local SQLite dry-run only |

## 2. Recorded Local Baseline (Commit `9609f65`)

- **Environment:** Local Windows development workstation (non-CI, isolated SQLite / synthetic fixtures).
- **Live adapters:** All four disabled (`enforcement_enabled=false`, `is_simulated=true`).
- **Results:**
  - `scripts/evaluate_v07_independent.py`: **`14/14` passed** (`TP=6, FP=0, TN=8, FN=0`, `synthetic_only: true`, fixture SHA-256 `376C166C06D8EC74D8650F1A0C590573EAF097102F5B1C4D3BA8738FF9CBE355`).
  - `tests/test_v23_core_integration.py`: **`1 passed`** (raw-log replay integration path).
  - Frontend ESLint: **`0` errors, `0` warnings**.
  - Frontend Vitest (`npx vitest run --testTimeout=15000`): **`23/23` files, `69/69` tests passed**.
  - Frontend Vite production build (`npm run build`): **succeeded (`3447` modules)**.

## 3. Not Yet Measured (Do Not Fabricate)

- Events/second & p50/p95 latency on a dedicated Linux reference VM (2 vCPU / 4 GB RAM).
- Real-world telemetry false-positive / false-negative rates across production networks.
- Real-LLM multi-agent cost, latency, and accuracy benchmarks vs. deterministic fallback.
- Live Docker Compose fresh-install wall-clock time on a clean GitHub Actions runner.
