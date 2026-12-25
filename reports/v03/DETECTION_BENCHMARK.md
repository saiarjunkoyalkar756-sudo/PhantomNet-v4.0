# PhantomNet V0.3 — Detection & Performance Benchmark

> **Honesty notice:** All metrics below are from **synthetic offline datasets** (`is_synthetic=True`). They validate deterministic rule behavior and processing speed, **not** real-world attack detection accuracy.

## 1. Synthetic Smoke Matrix (`scripts/benchmark_v03_offline.py`)
Sample size: `16` labelled cases (`2` positive + `2` negative per domain).

| Domain | TP | FP | TN | FN | Precision | Recall | F1 | FPR | FNR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `ssh` | 2 | 0 | 2 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.0000 |
| `web` | 2 | 0 | 2 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.0000 |
| `port_scan` | 2 | 0 | 2 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.0000 |
| `exfil` | 2 | 0 | 2 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.0000 |
| **Aggregate** | **8** | **0** | **8** | **0** | **1.0000** | **1.0000** | **1.0000** | **0.0000** | **0.0000** |

## 2. Independent Held-Out v1 (`tests/fixtures/ssh_heldout_set.json`, retired)
- **Result:** **`FAIL`** (`0` misses, `2` false positives from evaluator labeling flaw on `ho-06` & `ho-07`, `0` unsupported claims, `0` errors/skips).
- Uncovered 2 real code defects (`accepted for invalid user` parser ordering + duplicate spraying failure incident), both fixed in `0529793`.

## 3. Measured Offline Performance (`scripts/benchmark_v03_offline.py`)
Environment: Windows (`win32`), Python `3.10.5`, single-process offline run.

| Benchmark | Measured Value |
| --- | ---: |
| Bulk event count | `500` synthetic events |
| `correlate_attack_chains()` latency | `54.911 ms` |
| Processing throughput | **`9,105.7 events/sec`** |
| Findings emitted | `20` |
| Audit sign + checkpoint + verify (`200` HMAC records) | `15.506 ms` (`chain_valid=true`) |
