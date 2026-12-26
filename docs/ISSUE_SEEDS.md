# Seed Good-First-Issues (5 Starter Issues)

Copy these into GitHub Issues with labels `good-first-issue` / `help-wanted` once the repository is live.

## 1. `[docs] Fix relative links and spelling pass across docs/README.md`
- **Labels:** `good-first-issue`, `documentation`
- **Scope:** Verify every relative Markdown link in `docs/README.md` and `README.md` resolves to an existing file.
- **Acceptance criteria:** Zero broken links; `python3 scripts/check_security_invariants.py` exits `0`; no banned buzzwords introduced.

## 2. `[tests] Expand unit tests for malformed timestamps in unified_pipeline.py`
- **Labels:** `good-first-issue`, `testing`
- **Scope:** Add synthetic edge-case tests (empty timestamp, timezone-less ISO, invalid month, duplicate event ID) in `tests/test_v21_unified_pipeline.py`.
- **Acceptance criteria:** New tests pass via `python3 -m pytest tests/test_v21_unified_pipeline.py` with no skipped cases and zero live network calls.

## 3. `[a11y] Audit keyboard navigation & ARIA labels on dashboard filter bars`
- **Labels:** `good-first-issue`, `frontend`, `accessibility`
- **Scope:** Verify focus ring visibility, `aria-label`, and Enter/Space activation on filter controls in `dashboard_frontend/src/components/platform/`.
- **Acceptance criteria:** `npm run lint`, `npx vitest run --testTimeout=15000`, and `npm run build` all pass with zero warnings/errors.

## 4. `[deploy] Verify healthcheck timings on deploy/community/docker-compose.yml`
- **Labels:** `good-first-issue`, `docker`, `help-wanted`
- **Scope:** Test `docker compose -f deploy/community/docker-compose.yml up -d` on a clean Linux host/VM and document observed cold-start times for `postgres`, `redis`, `backend`, and `frontend`.
- **Acceptance criteria:** `docker compose config -q` exits `0`; findings documented in `docs/OPEN_SOURCE_SELF_HOSTING.md`; loopback-only port bindings preserved.

## 5. `[cli] Add --json output option to phantomnet-cli doctor`
- **Labels:** `good-first-issue`, `cli`, `enhancement`
- **Scope:** Extend `phantomnet-cli doctor` to accept `--json` for machine-readable sanitized diagnostics while strictly never printing `.env` secret values.
- **Acceptance criteria:** `bash -n phantomnet-cli` exits `0`; `./phantomnet-cli doctor --json` outputs valid JSON with zero secrets redacted/leaked.
