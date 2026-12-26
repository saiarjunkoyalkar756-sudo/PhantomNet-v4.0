# Repository Go-Live Checklist (Owner Actions)

> **Status:** Prepared locally. Every box below requires GitHub repository admin access or explicit owner action.

## 1. Repository Identity & Consolidation
- [ ] Consolidate sibling repositories (`PhantomNet-v4.0` vs. `Phantomnet`) into one canonical repo; archive the secondary repo with a forward pointer in its README.
- [ ] Rename the GitHub default branch to `main`.
- [ ] Set repository description:
  `Self-hosted, open-source SOC with evidence-bound detection and governed, fail-closed response — the defensive mirror of autonomous red-team platforms.`
- [ ] Set repository topics:
  `soc`, `siem`, `security-operations`, `self-hosted`, `docker`, `fastapi`, `react`, `mitre-attck`, `open-source`.
- [ ] Export `.github/social-preview.svg` to PNG (`1280×640`) and upload under **Settings → General → Social preview**.

## 2. Community & Security Features
- [ ] Enable **GitHub Discussions** (General, Q&A, Show and tell, Ideas).
- [ ] Enable **Private Vulnerability Reporting** (Settings → Code security and analysis).
- [ ] Confirm public visibility of [docs/ROADMAP.md](ROADMAP.md), [GOVERNANCE.md](../GOVERNANCE.md), [SECURITY.md](../SECURITY.md), [CONTRIBUTING.md](../CONTRIBUTING.md), [CODE_OF_CONDUCT.md](../CODE_OF_CONDUCT.md), and [SUPPORT.md](../SUPPORT.md).
- [ ] Seed the 5 starter issues from [docs/ISSUE_SEEDS.md](ISSUE_SEEDS.md) with `good-first-issue` / `help-wanted` labels.

## 3. Branch Protection on `main`
- [ ] Require a pull request before merging (at least 1 review once co-maintainers join).
- [ ] Require status checks to pass before merging:
  - `security-invariants` (`.github/workflows/security-invariants.yml`)
  - `tests` / CI matrix (`.github/workflows/ci-hardening.yml` / `.github/workflows/ci.yml`)
  - Dashboard lint & build + Portal lint & build
- [ ] Require branches to be up to date before merging.
- [ ] Block force pushes and branch deletions on `main`.

## 4. License & First Release
- [ ] Sign off on [docs/LICENSE_DECISION.md](LICENSE_DECISION.md) / [docs/adr/0001-license-decision.md](adr/0001-license-decision.md) (`MIT` vs. `AGPL-3.0` vs. `Apache-2.0+CLA`).
- [ ] Run `./scripts/release_preflight.sh v0.1.0` locally before tagging.
- [ ] Push approved commits, create signed tag `v0.1.0`, verify `.github/workflows/release.yml` publishes multi-arch GHCR images + SBOM + `SHA256SUMS` + build provenance, and confirm anonymous `docker pull` succeeds.
- [ ] Publish [RELEASE_NOTES_v0.1.0.md](../RELEASE_NOTES_v0.1.0.md) as the GitHub Release body.

## 5. Proof & Launch Assets
- [ ] Capture 9 real UI screenshots + 20-second demo GIF using [scripts/capture_screenshots.sh](../scripts/capture_screenshots.sh) and [scripts/record_demo.md](../scripts/record_demo.md).
- [ ] Drop PNGs into `docs/screenshots/` per [docs/screenshots/README.md](screenshots/README.md).
- [ ] Run Linux VM benchmark per [docs/BENCHMARK_RUNBOOK.md](BENCHMARK_RUNBOOK.md) and publish measured results in [docs/BENCHMARKS.md](BENCHMARKS.md).
