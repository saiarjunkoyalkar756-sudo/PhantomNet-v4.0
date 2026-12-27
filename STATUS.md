# PhantomNet Session Status

- **Updated:** 2026-12-26
- **Canonical Remote:** `origin` (`https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0.git`)
- **Do NOT push to:** `phantomnet` remote (separate live project)
- **Pushed `main` SHA:** `c3341f12a1dff095a82e8859f718febbbe1df03b`
- **Pushed Signed Tag `v0.1.0`:** `184f6a527ab614404ed21fa26ee3f37394d34136` (`TAG_MODE=signed`)
- **Safety Invariants:** `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false`, all 4 live adapters disabled.

## Done
- **T9 (`d29bd2d`):** Applied canonical `MIT` `LICENSE`, SPDX headers on 10 load-bearing files, marked `ADR-0001` Accepted.
- **T10 (`e4c8ab4`):** Generated `.github/social-preview.png` (`1280×640`) and wrote `docs/GO_LIVE_MANUAL_STEPS.md`.
- **T11 (`b8b9119`):** Added `.github/workflows/verify-install.yml` (clean-runner anonymous clone + `./install.sh` + HTTP `200` + log secret scan).
- **T12 (`72b774e`):** Cut `## [0.1.0] - 2026-12-26` in `CHANGELOG.md` and added `.github/workflows/verify-release.yml` (anonymous pull by tag & digest + `SHA256SUMS`/SBOM check).
- **T14 (`c3341f1`):** Updated `README.md` badges/clone URL and `CONTRIBUTING.md` clone URL to `PhantomNet-v4.0`.
- **T15 (`18db972`):** Published root `ROADMAP.md` (`v0.1` / `v0.2` / `v0.3`).
- **Push verified (`git ls-remote origin`):** Both `refs/heads/main` and signed `refs/tags/v0.1.0` pushed cleanly (exit `0`).

## GitHub Actions URLs to Watch (`gh` CLI not installed locally)
- All runs: `https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0/actions`
- `security-invariants.yml`: `https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0/actions/workflows/security-invariants.yml`
- `ci-hardening.yml`: `https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0/actions/workflows/ci-hardening.yml`
- `verify-install.yml`: `https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0/actions/workflows/verify-install.yml`
- `release.yml`: `https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0/actions/workflows/release.yml`
- `verify-release.yml`: `https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0/actions/workflows/verify-release.yml`
- Dependabot notice from push (20 alerts: 2 critical, 5 high, 10 moderate, 3 low): `https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0/security/dependabot`

## BLOCKED-ON-OWNER (Manual Web UI — `gh` CLI absent)
- Complete `docs/GO_LIVE_MANUAL_STEPS.md`: confirm repo visibility is **Public**, upload `.github/social-preview.png`, set description & topics, enable Discussions (seed 2 posts) + Private Vulnerability Reporting, configure branch protection on `main`, seed the 5 issues from `docs/ISSUE_SEEDS.md`.
- Capture 9 real screenshots + 20s GIF (`scripts/capture_screenshots.sh`, `scripts/record_demo.md`) and run Linux VM benchmark (`docs/BENCHMARK_RUNBOOK.md`).
- Triage the 20 Dependabot alerts reported by GitHub on push.

## Next
1. Watch the 5 GitHub Actions workflows above to green and paste their exact run URLs here.
2. Complete `docs/GO_LIVE_MANUAL_STEPS.md` and capture screenshots/GIF/benchmarks.

## T17-diagnosis (2026-12-27)
Note: `gh` CLI is not installed on Windows or WSL, so diagnosis was performed directly against git index modes, EOL metadata, and workflow YAML.

- **Primary root cause (all 3 failing runs — `release.yml` 51913808425, `security-invariants.yml` 51916905796, `verify-install.yml` 51916905792):**
  - `git ls-files --stage` shows **`100644` (non-executable)** on `install.sh`, `update.sh`, `backup.sh`, `scripts/release_preflight.sh`, `scripts/capture_screenshots.sh`, and 6 other `.sh` files because they were committed from Windows without `+x`.
  - On Linux `ubuntu-latest` runners, `bash -n install.sh` passes, then **`./install.sh --dry-run`** / **`./install.sh --allow-root`** exits immediately (~3s) with `Permission denied` (exit `126`).
- **Secondary checks:**
  - (a) CRLF: `i/lf` in git index for `install.sh`, `update.sh`, `backup.sh`, `phantomnet-cli`, but **no `.gitattributes`** exists and `core.autocrlf=true`; 5 older scripts show `w/crlf` in working tree (`scripts/install_sensor_agent.sh`, `scripts/preflight_self_hosted_release.sh`, `scripts/run_docker_recovery_validation.sh`, `scripts/run_docker_topology_validation.sh`, `scripts/run_docker_wazuh_governed_response_dry_run.sh`). Fix: add `.gitattributes` enforcing `eol=lf`.
  - (b) `release.yml` `fresh-install-smoke`: Ubuntu runner includes Docker, but `attest-and-sbom` omitted `syft-sbom.json` from `upload-artifact` and did not lowercase GHCR owner or publish assets onto the GitHub Release page for `verify-release.yml`.
  - (c) `release.yml` has `workflow_dispatch:` trigger, so after pushing fixes to `main` we can dispatch it or cut `v0.1.1` (leaving pushed tag `v0.1.0` untouched).
  - (d) Commits `2e716c2`/`6c4aa64` added no shell scripts; the failure was already present on `install.sh` (`100644`).

## T18-diagnosis (2026-12-27)
Note: `gh` CLI is not installed on Windows or WSL, so diagnosis was performed by running the exact `ci.yml` audit/quality checks locally.

- **Confirmed `ci.yml` red causes (`npm audit --audit-level=low`):**
  1. `dashboard_frontend`: `semver 6.0.0 - 6.3.1` (moderate, `GHSA-rfgr-cjwv-66j6`, ReDoS in range parsing) — **exit `1`** → fixed via `npm audit fix` (**exit `0`, 0 vulnerabilities**).
  2. `phantomnet-website`: `es-toolkit >=1.26.0 <1.53.1` (high, `GHSA-mc5p-3gj7-h877`) + `semver` (moderate, `GHSA-rfgr-cjwv-66j6`) — **exit `1`** → `npm audit fix` applied.
- **2 Critical GitHub Dependabot alerts:** `gh` CLI unavailable locally; cannot inspect exact Python/GH Dependabot CVEs from this terminal. Owner should open `https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0/security/dependabot` and paste the 2 critical CVEs for immediate patch/accepted-risk triage.
- **Release status:** `v0.1.0` tag (`184f6a5`) left untouched. Prepared `v0.1.1` changelog cut, `RELEASE_NOTES_v0.1.1.md`, preflight verification, and signed tag push.
