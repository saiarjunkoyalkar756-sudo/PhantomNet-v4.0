# GitHub Go-Live Manual Click-Paths

Because `gh` CLI is not installed/authenticated on this machine, perform these steps once in the GitHub web UI after confirming the canonical repository (`origin`: `PhantomNet-v4.0` vs. `phantomnet`: `Phantomnet`).

## 1. Make Repository Public & Set Identity
1. Go to **Settings → General**.
2. Under **Danger Zone → Change repository visibility**, select **Public** (required for anonymous clone & anonymous GHCR pulls).
3. On the repository home page, click the gear icon next to **About**:
   - **Description:** `Self-hosted, open-source SOC with evidence-bound detection and governed, fail-closed response — the defensive mirror of autonomous red-team platforms.`
   - **Topics:** `security`, `threat-intelligence`, `siem`, `self-hosted`, `docker`, `fastapi`, `react`, `redpanda`, `open-source`
4. Go to **Settings → General → Social preview → Edit → Upload an image** and upload `.github/social-preview.png` (`1280×640`).

## 2. Default Branch & Branch Protection
1. Go to **Settings → General → Default branch** and switch to `main`.
2. Go to **Settings → Branches → Add branch protection rule** for `main`:
   - Check **Require a pull request before merging** → **Require approvals: 1**.
   - Check **Require status checks to pass before merging** → require:
     - `invariants` (`.github/workflows/security-invariants.yml`)
     - `pytest-matrix` & `frontend-builds` & `shellcheck` (`.github/workflows/ci-hardening.yml`)
     - `verify-install` (`.github/workflows/verify-install.yml`)
   - Check **Require branches to be up to date before merging**.
   - Check **Do not allow bypassing the above settings** (include administrators).
   - Leave **Allow force pushes** and **Allow deletions** unchecked.

## 3. Enable Discussions & Private Vulnerability Reporting
1. Go to **Settings → General → Features**, check **Discussions**.
   - Create 2 starter posts: **Welcome** (links quickstart + `CONTRIBUTING.md`) and **Roadmap Q&A** (links `ROADMAP.md`).
2. Go to **Settings → Code security and analysis → Private vulnerability reporting** → **Enable**.

## 4. Seed 5 Good-First-Issues
1. Go to **Issues → Labels** and ensure `good-first-issue` and `help-wanted` exist.
2. Copy each of the 5 starter issue bodies from [docs/ISSUE_SEEDS.md](ISSUE_SEEDS.md) into **Issues → New issue**.

## 5. Push, Tag `v0.1.0`, and Verify Release
1. Push `main` and tag `v0.1.0`:
   ```bash
   git push -u origin main
   git tag -s v0.1.0 -m "PhantomNet v0.1.0"   # or -a if no signing key
   git push origin v0.1.0
   ```
2. Watch **Actions** until `release.yml`, `verify-release.yml`, `verify-install.yml`, `security-invariants.yml`, and `ci-hardening.yml` are all green.
3. Confirm the `v0.1.0` GitHub Release displays `sbom.json`, `syft-sbom.json`, `SHA256SUMS`, and provenance attestation.
