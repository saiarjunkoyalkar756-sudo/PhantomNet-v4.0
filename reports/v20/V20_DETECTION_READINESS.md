# PhantomNet V2.0 — Real-World Detection Readiness

## Current Validated Baseline (Offline / Synthetic Only)
- **SSH, web, port scan, exfil, attack-chain detectors:** Implemented & tested offline.
- **Offline throughput baseline (V0.3):** `9,105.7 events/sec` on synthetic replay (`scripts/benchmark_v03_offline.py`).
- **Decision-quality eval (V0.7):** `14/14` passed, `TP=6, FP=0, TN=8, FN=0` (`synthetic_only: true`).
- **Real-world detection accuracy:** **NOT ESTABLISHED.**

## Required Before Any Real-World Accuracy Claim
1. Independently collected, sanitized, labeled datasets per domain (SSH, web, scan, DNS, exfil, multi-stage chains) with frozen SHA-256 checksums never used during rule tuning.
2. Minimum benign volume baseline per domain to estimate operational false-positive rate (FPR) under realistic noise.
3. Real-LLM single-agent vs. 9-agent comparative benchmark reporting model name, cost per investigation, latency, and unsupported-claim rate (no mock substitution).
4. Shadow-mode soak period under written authorization JSON tracking operator verdicts (`confirmed` / `false_positive` / `inconclusive`).
