# PhantomNet Session Status

- **Updated:** 2026-12-26
- **Branch:** `feat/platform-v0.2-polish`
- **Remote Push / Deploy:** None (local-only commits for owner review)
- **Safety Invariants:** `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false`, all 4 live adapters disabled.

## Done
- **Blueprint P0–P2 (`a194c3d`, `6ca6550`, `15cd1df`):** Governance docs, ADRs, incident kit, `install.sh` / `update.sh` / `backup.sh`, `phantomnet-cli` (`health`/`doctor`), `scripts/check_security_invariants.py`, `security-invariants.yml`, `release.yml`, `docs/README.md`, `docs/threat-model.md`, `docs/BENCHMARKS.md`, `docs/COMPARISON.md`, `.github/social-preview.svg`.
- **T1–T7 (`4f51474`):** `docs/REPO_GO_LIVE_CHECKLIST.md`, `docs/LICENSE_DECISION.md`, `scripts/release_preflight.sh`, `RELEASE_NOTES_v0.1.0.md`, `README.md` v3, `docs/screenshots/README.md`, `CONTRIBUTING.md`, `docs/ISSUE_SEEDS.md`, `CODE_OF_CONDUCT.md` escalation path, `.github/workflows/ci-hardening.yml`, `scripts/capture_screenshots.sh`, `scripts/record_demo.md`, `docs/BENCHMARK_RUNBOOK.md`.
- **T0 (V2.4):** Fixed `_normalize_zeek_ts` / `_safe_int` overflow handling in `unified_pipeline.py`, added `422` `ValueError` guard in `replay_offline_logs_route`, fixed legacy+new pagination dedupe in `investigation_repository.py`. Verified: `35` backend tests passing (`3` skipped), `25/25` frontend Vitest files (`78/78` tests; 3 initially timed out under parallel load, passed `3/3` on retry), ESLint exit `0`, Vite build exit `0` (`3447` modules), `check_security_invariants.py` exit `0`.

## Blocked (Owner Decisions / Remote Actions)
- **DECISION REQUIRED: OWNER** — Choose license in `docs/LICENSE_DECISION.md` (`MIT` vs. `AGPL-3.0` vs. `Apache-2.0+CLA`).
- **Owner GitHub actions** (`docs/REPO_GO_LIVE_CHECKLIST.md`): consolidate sibling repo, rename default branch to `main`, upload PNG of `.github/social-preview.svg`, enable Discussions & Private Vulnerability Reporting, configure branch protection.
- **Owner release & proof actions:** push + signed tag `v0.1.0` + verify anonymous GHCR pull, capture 9 screenshots + 20s GIF + Linux VM benchmark results.

## Next
1. Owner reviews commits `a194c3d`..HEAD and completes `docs/LICENSE_DECISION.md`.
2. Owner executes `docs/REPO_GO_LIVE_CHECKLIST.md` and triggers first tagged release (`./scripts/release_preflight.sh v0.1.0`).
3. Capture real screenshots/GIF (`scripts/capture_screenshots.sh`, `scripts/record_demo.md`) and run Linux VM benchmark (`docs/BENCHMARK_RUNBOOK.md`).
