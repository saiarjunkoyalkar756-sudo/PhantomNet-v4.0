# PhantomNet v0.1.0 Release Notes (Template)

> **Status:** Draft template — do not publish until the owner signs off on the license ADR, pushes commits, tags `v0.1.0`, and verifies CI + anonymous GHCR image pull.

## Highlights
- **Defensive positioning & governance reset:** Rewritten README, `CONTRIBUTING.md` (with 4 review-law security invariants), `SECURITY.md` (private reporting & SLA targets), `CODE_OF_CONDUCT.md`, `GOVERNANCE.md`, `SUPPORT.md`, and ADRs.
- **PostgreSQL-first community deployment:** One-command `./install.sh`, `./update.sh`, and `./backup.sh` with loopback-only bindings, `0600` `.env`, and disabled response adapters by default (`PN_RESPONSE_ADAPTERS=disabled`).
- **Evidence-bound detection & governed response:** Canonical event pipeline, nine-agent decision quality with independent QA challenge, append-only investigation lifecycle, and HMAC-signed fail-closed audit chain.
- **Diagnostics & supply-chain prep:** `phantomnet-cli health` / `doctor`, `scripts/check_security_invariants.py`, `scripts/release_preflight.sh`, and multi-arch release workflow with SBOM, `SHA256SUMS`, and build provenance attestation.

## Quick Start (One-Liner)

```bash
docker compose -f deploy/community/docker-compose.yml up -d
```

Or run `./install.sh` to generate fresh random secrets into `deploy/community/.env` (`0600`), keep all response adapters disabled, start the stack, and wait for `/health`.

## Verify Anonymous GHCR Pull

```bash
docker logout ghcr.io
docker pull ghcr.io/<OWNER>/phantomnet-backend:v0.1.0-amd64
```

Verify release artifacts (`sbom.json` / `syft-sbom.json` and `SHA256SUMS`):

```bash
sha256sum -c SHA256SUMS
```

## Upgrade & Rollback
- **Upgrade:** Run `./update.sh` (checks PostgreSQL major version compatibility, pulls pinned images, restarts to apply migrations, verifies `/health`).
- **Rollback:** Pin `PN_VERSION` in `deploy/community/.env` back to the previous tag and run `docker compose -f deploy/community/docker-compose.yml up -d`. Always restore matching `.env` / key material alongside any database backup.

## Known Limitations
- All committed detection/decision-quality evaluations (`14/14` V0.7 independent eval) are **offline and synthetic**; real-world detection accuracy is not yet established.
- All four live containment adapters (`endpoint_containment`, `aws_security_group_containment`, `wazuh_active_response`, `telemetry_replication`) remain disabled by default.
- Dedicated Linux reference VM benchmarks and 9 UI screenshots / demo video are pending owner capture.
