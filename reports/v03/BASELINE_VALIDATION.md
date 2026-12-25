# PhantomNet V0.3 — Milestone A: Baseline Validation

- **Repository:** `C:\Users\koyal\Downloads\phantomnet\PhantomNet-v4.0`
- **Branch:** `feat/platform-v0.2-polish`
- **Verified HEAD:** `1d51c72265de7a68937be36fd24aa2dd5e1b3fe4` (`13` local commits since `b3ceb32`, **not pushed**)
- **Environment:** Windows 10/11 (`win32`), Python `3.10.5`, Node `v24.14.1`, npm `11.11.0`, `pytest 7.4.3`
- **Safety Posture:** `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`. All four live adapters/transports (`endpoint_containment`, `aws_security_group_containment`, `wazuh_active_response`, `telemetry_replication`) remain disabled.
- **Protected Files:** All verified untouched and unstaged (`backend_api/shared/database.py`, `main.py`, `tests/test_studio_phase5.py`, exploration graph service/migration, `docs/PHASE_U_*`, `files.txt`, `m`).

---

## 1. Targeted V0.3 Baseline Suite (15 Files)

```text
pytest -q tests/test_ssh_detection_phase2.py tests/test_phase3_ssh_e2e_scenarios.py \
  tests/test_authlog_replay.py tests/test_log_replay.py tests/test_ai_defence_engine_ssh_e2e.py \
  tests/test_evaluate_ssh_heldout_script.py tests/test_governance_invariants.py \
  tests/test_stage2_product_path_api.py tests/test_stage3_hardening.py \
  tests/test_stage4_shadow_ingestor.py tests/test_stage5_detection_expansion.py \
  tests/test_stage5_intrusion_api.py tests/test_pfirewall_replay.py \
  tests/test_secret_configuration.py tests/test_legacy_soar_engine_boundary.py
→ 51 passed, 13 warnings in 4.23s (exit 0)
```

---

## 2. Full Collectable Suite Baseline (Recorded at `33e9e5e`, `task-4249`)

- Command: `pytest -q --tb=short --ignore=tests/test_wazuh_pilot_forwarder.py --ignore=tests/linux/test_agent_linux.py --ignore=tests/windows/test_agent_windows.py`
- Result: **`11 failed, 811 passed, 6 skipped, 280 warnings in 624.21s`** (down from `13` failures at `62d4b60` after deleting unused legacy `playbooks.py` and updating `test_secret_configuration.py` for conditional `PHANTOMNET_GRAPH_BACKEND=neo4j`).

### Failure Classification
| Category | Count | Details |
| --- | ---: | --- |
| **Environmental (Windows host)** | `7` | `3× test_self_hosted_release_preflight.py` (`WinError 193` invoking `.sh` without `bash`); `4× tests/unit/test_platform_utils.py` (`os.geteuid` / `os.getuid` missing on Windows). |
| **Order-dependent / flaky** | `4` | `test_phase7_self_hosted_deployment.py` (global metrics registry leak `reason="tenant_tokens"`), `test_phase_r_integration.py` (`aiosqlite` shared-cursor reset), `test_studio_phase2.py`, protected `test_studio_phase5.py`. All 4 **passed isolated** in clean worktrees at both `b3ceb32` and `62d4b60`. |
| **Uncollectable on Windows** | `3` | `test_wazuh_pilot_forwarder.py` (`fcntl`), `tests/linux/test_agent_linux.py` (`docker.errors`), `tests/windows/test_agent_windows.py` (`docker.errors`). |
| **Fixed in this lineage** | `2` | `test_legacy_soar_engine_boundary.py` (`8/8` pass after deleting unused `playbooks.py`); `test_secret_configuration.py` (`6/6` pass after testing both `postgres` and `neo4j` backends). |
| **Confirmed product defects open** | `0` | In the 15-file V0.3 baseline suite. |

---

## 3. Commits Verified Since `b3ceb32`

All `13` commits (`4e112f4` → `1d51c72`) exist locally on `feat/platform-v0.2-polish`, are atomic, and contain zero pushes or modifications to protected files.
