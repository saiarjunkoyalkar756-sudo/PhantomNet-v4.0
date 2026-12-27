# PhantomNet v0.1.1 Release Notes

> **Release history note:** The `v0.1.0` tag exists in Git (`184f6a5`) but was never published with release assets. **`v0.1.1` is the first published release.**

## Highlights
- **Fresh-install CI fix (`a610d9a`):** Added `.gitattributes` (`eol=lf`) and executable (`100755`) bits on all shell scripts so `./install.sh`, `./update.sh`, and `./backup.sh` run cleanly on Linux hosts and GitHub Actions runners.
- **Release integrity artifacts (`4a23509`):** Multi-arch GHCR images (`linux/amd64`, `linux/arm64`), `sbom.json` (`cyclonedx-py`), `syft-sbom.json` (`syft`), `SHA256SUMS`, and build-provenance attestation attached to this release.
- **Dependency security fixes:** Cleared `npm audit --audit-level=low` in both `dashboard_frontend` (`semver` `GHSA-rfgr-cjwv-66j6`) and `phantomnet-website` (`es-toolkit` `GHSA-mc5p-3gj7-h877`, `semver` `GHSA-rfgr-cjwv-66j6`).

## Quick Start (One-Liner)

```bash
./install.sh
```

Or run the PostgreSQL-first community Compose profile directly after copying `deploy/community/.env.example`:

```bash
docker compose -f deploy/community/docker-compose.yml up -d
```

## Verify Anonymous GHCR Pull & Checksums

```bash
docker logout ghcr.io
docker pull ghcr.io/saiarjunkoyalkar756-sudo/phantomnet-backend:v0.1.1-amd64
sha256sum -c SHA256SUMS
```

## Upgrade & Rollback
- **Upgrade:** `./update.sh` (checks PostgreSQL major version compatibility, pulls pinned images, restarts stack for migrations, verifies `/health`).
- **Rollback:** Pin `PN_VERSION` in `deploy/community/.env` to the previous tag and run `docker compose -f deploy/community/docker-compose.yml up -d`.

## Known Limitations
- Committed detection/decision-quality evaluations (`14/14` V0.7, `TP=4, FP=0, TN=4, FN=0` V0.5) are **offline and synthetic**; real-world live accuracy is not yet established.
- All 4 live containment adapters remain disabled by default (`PN_RESPONSE_ADAPTERS=disabled`).
- Real-LLM accuracy/cost benchmark is `NOT_OPERATIONALLY_VERIFIED` locally (no local credentials configured).
