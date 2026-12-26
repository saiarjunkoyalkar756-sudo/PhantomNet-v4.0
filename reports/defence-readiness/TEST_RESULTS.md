# Test & Verification Results

- **Date:** 2026-12-26
- **HEAD:** `8c184b9` (`feat/platform-v0.2-polish`; `main` pushed at `c3341f1`, signed tag `v0.1.0` at `184f6a5`)

| Check / Command | Exit Code | Key Output |
|---|---|---|
| `python scripts/check_security_invariants.py` | `0` | `OK: 23 required files, 0 banned buzzwords, 0 secret hits, compose/env/release invariants verified.` |
| `python scripts/evaluate_v07_independent.py` | `0` | `14/14` passed, `TP=6, FP=0, TN=8, FN=0`, `precision=1.0, recall=1.0, f1=1.0, fpr=0.0`, `synthetic_only: true` |
| `python scripts/evaluate_v05_suite.py` (no `PYTHONPATH`) | `1` | `ModuleNotFoundError: No module named 'backend_api'` (invocation gap) |
| `PYTHONPATH=. python scripts/evaluate_v05_suite.py` | `0` | `TP=4, FP=0, TN=4, FN=0`, attack chain reconstructed (`16` events, `24` nodes, `23` observed / `7` inferred edges) |
| V2.4/V2.3/V2.1/V1.5/preflight/platform_utils pytest (`7e7e911`) | `0` | `35` passed, `3` skipped (after fixing `_normalize_zeek_ts`, `_safe_int`, `422` guard, and pagination dedupe) |
| Dashboard ESLint (`dashboard_frontend`, `npm run lint`) | `0` | Clean |
| Dashboard Vitest (`dashboard_frontend`) | `0` | `25/25` files, `78/78` tests (3 initially timed out under parallel load; passed `3/3` on retry) |
| Dashboard Vite build (`dashboard_frontend`, `npm run build`) | `0` | `3447` modules built |
| `./scripts/release_preflight.sh v0.1.0` | `0` | Changelog `[0.1.0]`, `RELEASE_NOTES_v0.1.0.md`, compose config OK |
| Local dashboard browser check (`127.0.0.1:5173`) | PASS (UI) | `6/6` views rendered, zero React crashes (backend unavailable as expected) |
| Tunneled VPS dashboard read-only check (`127.0.0.1:3000`) | PASS | `5/5` views `200 OK`, `enforcement=false`, zero credentials entered |
