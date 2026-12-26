# PhantomNet Autonomous Cyber Defence — Progress Log

- **Repository:** `C:\Users\koyal\Downloads\phantomnet\PhantomNet-v4.0`
- **Branch:** `feat/platform-v0.2-polish`
- **Safety Posture:** `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`. All live adapters (`endpoint_containment`, `aws_security_group_containment`, `wazuh_active_response`, `telemetry_replication`) remain disabled.
- **Protected Files (never modify/stage):** `backend_api/shared/database.py`, `main.py`, `tests/test_studio_phase5.py`, `backend_api/alembic/versions/a7b8c9d0e1f2_add_exploration_graph.py`, `backend_api/exploration_graph_service/`, `docs/PHASE_U_*`, `files.txt`, `m`.

---

## Verified Commit History (Local, Not Pushed)

| Commit | Summary |
| --- | --- |
| `b3ceb32` | Baseline (Phase AP independent final acceptance audit) |
| `4e112f4` | Live LLM `/workspace` chat, AI defence engine, network AI pillar, D3 graphs, AQ readiness docs |
| `62d4b60` | Fixed `containment_audit_records.record_id` uniqueness collision (`uuid4().hex[:8]`) + `tests/test_governance_invariants.py` (spies on all 4 live adapters, self-approval, reused approval, wrong target, altered/deleted/reordered chain, tail-truncation limitation) |
| `3c18032` | Deterministic SSH detection (`ssh_detection.py`), HMAC-SHA256 `account_token` (`authlog_to_replay_jsonl.py`), `log_replay.py` field preservation, locked `tests/fixtures/ssh_heldout_set.json`, Phase 2 & Phase 3 E2E tests |
| `d919d78` | Wired `detect_ssh_incidents()` & `validate_incident_claims()` into `ai_defence_engine.py`, split Phase 3 into 10 separately named tests (zero assertions removed: `39 -> 45`), updated `test_secret_configuration.py` for conditional `PHANTOMNET_GRAPH_BACKEND=neo4j` |
| `33e9e5e` | Deleted unused legacy `backend_api/soar_engine/playbooks.py` + added `scripts/evaluate_ssh_heldout.py` + dev-only unit tests |
| `1f044d2` | Committed formal evaluation definitions (`miss`, `false_positive`, `unsupported_claim`, `crash_or_skip`) |

---

## Stage 1 — SSH

- **Held-out set v1:** `tests/fixtures/ssh_heldout_set.json`
  - SHA-256: `B2DD257EE9F81F2D5A7D969AC2987993EB83714B85ABACD999A42B9411B74525`
- **Full collectable pytest suite (`task-4249`, at `33e9e5e`):**
  - Command: `pytest -q --tb=short --ignore=tests/test_wazuh_pilot_forwarder.py --ignore=tests/linux/test_agent_linux.py --ignore=tests/windows/test_agent_windows.py`
  - Result: **`11 failed, 811 passed, 6 skipped, 280 warnings in 624.21s`**
  - Fixed: `test_legacy_soar_engine_boundary.py` (`8/8`), `test_secret_configuration.py` (`6/6`)
  - Remaining 11 failures: 7 Windows-only environmental (`3x winerror 193` on `.sh` preflight, `4x os.geteuid/getuid` on Windows), 4 order-dependent/flaky (`test_phase7_self_hosted_deployment`, `test_phase_r_integration`, `test_studio_phase2`, protected `test_studio_phase5`) — all 4 passed isolated in clean worktrees at both `b3ceb32` and `62d4b60`.
- **Single held-out v1 evaluation run (at `1f044d2`):**
  - Result: **`FAIL`** (`EVAL_EXIT_CODE=1`)
  - Raw counts: `7` scenarios (`4` attack, `3` benign as labeled), `0` errors, `0` skipped, **`0` misses** (`4/4`), **`2` false positives**, **`0` unsupported claims**, **`0` QA-rejected claims**.
  - Findings:
    1. Evaluator labeling flaw in `ho-06-unrelated-activity` and `ho-07-prompt-injection` (both contain 5 failed + 1 accepted SSH login, lacked `labels_include`).
    2. Real parser ordering bug in `scripts/authlog_to_replay_jsonl.py` (`"invalid user"` matched before `"accepted "`).
    3. Duplicate `ssh_auth_failures_only` emitted alongside `ssh_password_spraying` in `ho-02`.
    4. Real LLM comparison not run locally (no API key env var set; no mock substituted).
- **Fixes applied & verified (zero threshold tuning, v1 held-out untouched):**
  1. `scripts/authlog_to_replay_jsonl.py`: check `"accepted "` before `"failed password"` / `"invalid user"` so `"Accepted password for invalid user ..."` parses as `ALLOW` / `ssh_auth_accepted`.
  2. `backend_api/traffic_intel/ssh_detection.py`: track `emitted_sources_spraying` so password spraying does not emit a duplicate `ssh_auth_failures_only` incident.
  3. `tests/test_ssh_detection_phase2.py`: added 2 dev-only regression tests (`test_accepted_password_for_invalid_user_parses_as_allow`, `test_password_spraying_does_not_emit_duplicate_failures_only`).
  4. Focused Stage 1 verification suite (`8` files): **`38 passed, 10 warnings in 2.90s` (exit `0`)**.
- **Status:** Stage 1 code fixes committed locally. **Waiting for a new independent SSH held-out set v2 from owner** (v1 is retired as seen).
- **Known Limitations:**
  - Tail truncation of forward hash chain (`records[:-1]`) is not detected by `verify_chain()` alone without an external pinned checkpoint (planned for Stage 3).
  - Real-model vs. single-agent comparison not yet run locally (no local LLM key configured).

---

## Stage 2 — Product Path (Complete Locally — Not Yet Deployed to VPS)
- Created `backend_api/traffic_intel/ssh_incident_service.py` (zero DB migrations; uses `GraphNodeRow(graph_scope="ssh_incident")` + `ExecutionEventRepository` + `append_record`/`verify_chain`).
- Added 6 tenant-scoped endpoints on `backend_api/gateway_service/traffic_intel_routes.py`:
  - `POST /api/platform/traffic-intelligence/ssh/analyze`
  - `GET /api/platform/traffic-intelligence/ssh/incidents`
  - `POST /api/platform/traffic-intelligence/ssh/incidents/{id}/review` (blocks self-approval -> `403`)
  - `POST /api/platform/traffic-intelligence/ssh/incidents/{id}/simulate` (requires approved -> `403`; zero live adapter calls)
  - `POST /api/platform/traffic-intelligence/ssh/incidents/{id}/rollback` (restores `normal`)
  - `GET /api/platform/traffic-intelligence/ssh/incidents/{id}/audit` (returns chain + `chain_valid`)
- **Real bug fixed:** `POST /api/platform/traffic-intelligence/replay` was missing `await db.commit()` after `ingest_synthetic_events()`.
- Created `dashboard_frontend/src/components/platform/SshIncidentsPanel.jsx`, wired API helpers in `platform.service.js`, and mounted inside `DefenceReadinessPage.jsx` (all labeled `Simulation-Only · enforcement=false`).
- Verified:
  - `pytest -vv tests/test_stage2_product_path_api.py` -> **`1 passed, 1 warning in 1.33s` (exit `0`)**
  - `npm run lint` -> **`0` errors, `0` warnings (exit `0`)**
  - `npm run build` -> **`built in 12.55s` (exit `0`)**
- Next task: Stage 3 (Hardening: external audit checkpoint design/implementation for tail truncation, LLM timeout/cost caps, auth & tenant isolation audit; Linux tests require Linux host/CI).

## Stage 3 — Hardening (Complete Locally — Linux Suite Requires Linux Host/CI)
- Extended `backend_api/audit_log_collector/integrity.py` with `create_audit_checkpoint()`, `verify_audit_checkpoint()`, and optional `expected_count` / `expected_tail_hash` on `verify_chain()` — **tail truncation (`records[:-1]`) is now detected**.
- Created `backend_api/audit_log_collector/checkpoint.py` (`FileAuditCheckpointStore`, atomic save/load via `PHANTOMNET_AUDIT_CHECKPOINT_FILE` with HMAC verification and scope isolation).
- Hardened `backend_api/runtime/ai_defence_engine.py` with `PHANTOMNET_LLM_MAX_TOKENS_PER_CALL` cost cap (clamped `32..512`, default `120`) and graceful `try/except` fallback on LLM timeout/exception.
- Created `tests/test_stage3_hardening.py` and verified:
  - `pytest -vv tests/test_stage3_hardening.py tests/test_governance_invariants.py tests/test_ai_defence_engine_ssh_e2e.py tests/test_stage2_product_path_api.py tests/test_tenant_isolation_and_audit_integrity.py` -> **`10 passed, 8 warnings in 14.29s` (exit `0`)**.
- **Limitation:** Linux-specific tests (`test_wazuh_pilot_forwarder.py`, `test_self_hosted_release_preflight.py`, `tests/unit/test_platform_utils.py`, `tests/linux/test_agent_linux.py`) cannot run on Windows and need a Linux host/CI.
- Next task: Stage 4 (Read-Only Monitoring) requires written authorization listing which systems may be monitored. Stage 5 (Detection Expansion: web exploitation, scanning, data exfiltration, attack-chain correlation) can be built and tested offline using synthetic fixtures only.

## Stage 4 — Read-Only Monitoring (Offline Contract Complete — Real Systems Blocked on Written Authorization)
- Created `backend_api/traffic_intel/shadow_ingestor.py` (`ShadowModeIngestor`, `MonitoringAuthorizationError`, `load_authorized_paths`):
  - **Fail-closed authorization guard:** refuses to read any path unless a written JSON authorization file sets `"authorized": true` and lists that exact resolved path in `"authorized_log_paths"`.
  - Persisted byte-offset cursor (handles restarts & log rotation), bounded dedup ring (`5000` hashes), malformed/dropped accounting, lag tracking, sensor health (`healthy`/`degraded`/`stale`), and operator shadow-mode verdict tracking (`true_positive`/`false_positive`/`benign_expected`/`needs_review`).
  - Strictly `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`.
- Created `tests/test_stage4_shadow_ingestor.py` and verified:
  - `pytest -vv tests/test_stage4_shadow_ingestor.py` -> **`2 passed in 0.79s` (exit `0`)**.
- **Blocked:** No real system logs may be monitored until you supply a written authorization file listing exact allowed paths/hosts.

## Stage 5 — Detection Expansion (Offline Synthetic Complete — Independent Held-Out Sets Pending)
- Created `backend_api/traffic_intel/intrusion_detectors.py` (`DETECTOR_VERSION = "intrusion-detectors-v1.0.0"`, `ai_model_used=False`, `enforcement_enabled=False`, `enforcement_executed=False`, `is_simulated=True`):
  1. `detect_web_exploitation()` — suspicious URI indicator patterns & HTTP `4xx`/`5xx` bursts (`web_probe_min_errors=5`, `web_probe_window_seconds=120`).
  2. `detect_port_scanning()` — distinct destination ports per source (`scan_min_distinct_ports=8`, `scan_window_seconds=120`).
  3. `detect_unusual_outbound_transfer()` — outbound byte volume (`exfil_bytes_threshold=50_000_000`, `exfil_window_seconds=300`).
  4. `correlate_attack_chains()` — multi-stage correlation across SSH, web, scan, and exfil findings (`chain_window_seconds=1800`, `chain_min_distinct_stages=2`).
- Extended `backend_api/traffic_intel/log_replay.py` nginx mapping to retain `request_path` and `bytes_sent` (still passed through `_scrub_metadata()`).
- Created `tests/test_stage5_detection_expansion.py` (attack & benign tests for all 4 detectors) and verified:
  - `pytest -vv tests/test_stage5_detection_expansion.py tests/test_log_replay.py tests/test_ssh_detection_phase2.py` -> **`12 passed in 0.69s` (exit `0`)**.
- Wired `POST /api/platform/traffic-intelligence/intrusion/analyze` in `backend_api/gateway_service/traffic_intel_routes.py` and verified:
  - `pytest -vv tests/test_stage5_intrusion_api.py tests/test_stage2_product_path_api.py` -> **`2 passed, 2 warnings in 4.04s` (exit `0`)**.
- **Limitation:** Independently written held-out sets for web exploitation, scanning, exfiltration, and attack chains are still pending from the owner.

## Stage 6 — Lab Containment (Pending)
- Isolated lab temporary IP block with approval, allowlist, expiry, rollback, kill switch. *(Blocked on written approval.)*

## Stage 7 — Pilot Readiness (Pending)
- Deployment guide, backup/restore, load test, security review, known limitations.

## Gap 1 — Live Traffic Analysis (Local Watcher Complete — Real Windows Firewall Log Needs Owner Admin Step)
- **Check performed:** `C:\Windows\System32\LogFiles\Firewall\pfirewall.log` is `NOT FOUND` on this PC (Windows Firewall dropped/allowed logging is disabled; enabling it requires an admin command — not executed without owner approval).
- **Reused components:** `phantomnet_agent/windows_collector.py`, `backend_api/traffic_intel/shadow_ingestor.py` (`load_authorized_paths`, `MonitoringAuthorizationError`), `backend_api/traffic_intel/unified_pipeline.py` (`parse_pfirewall_line`), `detect_port_scanning` (`intrusion_detectors.py`), `detect_ssh_incidents` (`ssh_detection.py`).
- **Built:** `scripts/live_windows_firewall_watcher.py` (authorization-gated, localhost-only API guard, restart-safe byte-offset cursor, SHA-256 dedup ring, log-rotation reset, zero live adapters) + `tests/test_gap1_live_firewall_watcher.py`.
- **Verified:**
  - `pytest -vv tests/test_gap1_live_firewall_watcher.py` -> `3 passed` (exit `0`)
  - `pytest -q tests/test_stage4_shadow_ingestor.py tests/test_stage5_detection_expansion.py tests/test_stage5_intrusion_api.py` -> `7 passed, 1 warning` (exit `0`)
- **Limitation / Waiting on Owner:** Real live VPS Tailscale scan verification (`< 60s` alert with no manual import) requires owner approval to enable Windows Firewall logging to `pfirewall.log` (admin PowerShell command) and supply a written authorization JSON file listing `C:\Windows\System32\LogFiles\Firewall\pfirewall.log`.

## Honest 0–10 Scorecard (Evidence-Based Only — Updated After Localhost Delivery Fix)

| Area | Score | Evidence / Why Not Higher |
| --- | :---: | --- |
| Detection | `5/10` | `evaluate_v07_independent.py` (`14/14`), `evaluate_v05_suite.py` (`TP=4, FP=0, TN=4, FN=0`), `test_gap1_live_firewall_watcher.py` (`5/5`). All synthetic; zero real-world live accuracy data. |
| Speed | `2/10` | Unit tests fast; zero Linux VM throughput/latency benchmarks measured yet. |
| Investigation | `6/10` | 9-agent decision quality, QA citation rejection, lifecycle governance, relational `InvestigationRepository` (`35` backend tests passing). Real-LLM benchmark `NOT_OPERATIONALLY_VERIFIED`. |
| Response | `4/10` | Approval gate, no self-approval, HMAC audit chain, rollback, all 4 adapters verified disabled default `"false"`. Zero live lab containment executed. |
| Reliability | `4/10` | Cursor persistence, dedup, overflow guards (`7e7e911`), watcher API failure handled honestly (`delivered=False`). Zero 72-hour continuous run yet. |
| Security | `4/10` | `check_security_invariants.py` exit `0`, loopback binds, zero secret leaks. Open risks: non-`HttpOnly` JWT cookies (`authStore.js`), VPS auto-auth discrepancy, 20 Dependabot alerts, exposed chat keys need rotation. |
| Usability | `6/10` | `README` v3, `install.sh`/`update.sh`/`backup.sh`, `phantomnet-cli doctor`, `6/6` UI views render cleanly (`25/25` Vitest files). Missing real 9 screenshots/GIF and live clean-runner CI confirmation. |
| External proof | `0/10` | Stays `0` until independent outside testers and a pilot user verify it. |

## Gap 1 Iteration — Localhost API Delivery & Benign Alert Bug Fix
- **Exit test:** multi-port scan delivers to localhost replay API, benign single-port traffic emits `0` alerts, connection failure reports `delivered=False` without crashing or leaking `PHANTOMNET_LOCAL_API_TOKEN`.
- **Real bug found & fixed:** `detect_ssh_incidents()` returns a dict, not a list of incidents — iterating `list(ssh_incidents)` previously emitted 11 false auth alerts on benign traffic! Fixed to read `ssh_result.get("incidents") or []`.
- **Verified:** `pytest -vv -p no:cacheprovider tests/test_gap1_live_firewall_watcher.py` -> **`5 passed in 4.39s`** (exit `0`).
- **Needs from owner:** approve enabling Windows Firewall logging (`Set-NetFirewallProfile ...`) + written authorization JSON file for `pfirewall.log` to run the live Tailscale VPS scan test.
