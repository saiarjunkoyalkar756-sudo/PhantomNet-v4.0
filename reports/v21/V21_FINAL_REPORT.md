# PhantomNet V2.1 — Unified Security Data & Detection Engine (Offline)

- **Branch:** `feat/platform-v0.2-polish`
- **Starting HEAD:** `0c9462c3d9d2c5513d73dcab27a9fed232ee79cb` (V2.0 docs)
- **Status:** COMPLETE (offline / synthetic / sanitized replay scope only)
- **Safety Posture:** `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false`. All 4 live adapters/transports remain disabled (`0` calls).

## Summary
- Added `backend_api/traffic_intel/unified_pipeline.py` (`UNIFIED_SCHEMA_VERSION = "2.1.0"`):
  - Source-specific offline parsers for SSH `auth.log` (`offline_replay:auth`, HMAC-SHA256 `account_token` pseudonymization, `"accepted "` ordered before deny), Windows `pfirewall.log` (`offline_replay:firewall`), Zeek JSON `conn`/`dns` (`offline_replay:zeek`), and HTTP Common/Combined access logs (`offline_replay:web`).
  - Deterministic SHA-256 `event_id` deduplication via `ingest_unified_offline_lines()`.
  - Direct compatibility with `NormalizedTrafficEvent` schema (fixed `event_category` mapping caught by Pydantic validation on first run).
- Added `tests/test_v21_unified_pipeline.py` feeding raw multi-source text lines through parsing, deduplication, HMAC pseudonymization, and all 9 specialist agents (`run_v06_decision_quality`) with spies on all 4 live adapters/transports.

## Validation Results
- `tests/test_v21_unified_pipeline.py`: `1 passed, 1 warning in 1.15s` (exit `0`).
- Other 17 regression files (in `task-5118`): `32 passed` (exit `0` excluding fixed V2.1 Pydantic literal).
- Independent offline evaluation (`n=14`): `14/14` passed, `TP=6, FP=0, TN=8, FN=0` (`synthetic_only: true`, exit `0`).
