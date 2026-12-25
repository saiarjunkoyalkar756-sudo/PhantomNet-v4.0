# PhantomNet V0.3 — Dataset Provenance

| Dataset | Location | IP Space / PII | Status |
| --- | --- | --- | --- |
| SSH Held-Out v1 | `tests/fixtures/ssh_heldout_set.json` | RFC 5737 only; synthetic usernames | **Retired (seen)** — SHA-256 `B2DD257EE9F81F2D5A7D969AC2987993EB83714B85ABACD999A42B9411B74525` |
| SSH Dev Tests | `tests/test_ssh_detection_phase2.py` | RFC 5737 only; fake accounts | Active development tests |
| Phase 3 E2E Scenarios | `tests/test_phase3_ssh_e2e_scenarios.py` | RFC 5737 only; fake accounts | Active E2E regression tests |
| Stage 5 Dev Tests | `tests/test_stage5_detection_expansion.py` | RFC 5737 only | Active attack/benign unit tests |
| Windows `pfirewall.log` Fixture | Generated inline in `tmp_path` (`tests/test_pfirewall_replay.py`) | RFC 5737 only | Active unit test |
| V0.3 Synthetic Smoke Benchmark | Inline in `scripts/benchmark_v03_offline.py` | RFC 5737 only | Synthetic smoke benchmark only |
| Independent Held-Out v2 (SSH, Web, Scan, Exfil, Chains) | **Pending from owner** | — | **Not yet provided** |

No production logs, real credentials, or unredacted usernames are stored in any repository dataset.
