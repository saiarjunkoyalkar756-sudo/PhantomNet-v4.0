# PhantomNet Roadmap

Themes organized by release line (no speculative dates). See [GOVERNANCE.md](GOVERNANCE.md) for how changes are prioritized via ADRs and [docs/ISSUE_SEEDS.md](docs/ISSUE_SEEDS.md) for starter contributor tasks.

## `v0.1` — Foundation & Self-Hosted Community Release (Current)
- PostgreSQL-first community Compose profile with loopback-only bindings (`deploy/community/docker-compose.yml`).
- Lifecycle scripts: `./install.sh`, `./update.sh`, `./backup.sh`, and `phantomnet-cli` (`health` / redacted `doctor`).
- Canonical raw-log ingestion (`SSH`, Windows `pfirewall.log`, Zeek, HTTP), deterministic detection, nine-agent decision quality with QA challenge, append-only investigation lifecycle.
- Fail-closed response governance (approval gates + HMAC-signed audit chain; all 4 live adapters disabled by default).
- Governance, threat model, ADRs, incident kit, CI invariants matrix, and release pipeline (`release.yml` + `verify-release.yml` + `verify-install.yml`).

## `v0.2` — Proof, Packaging & Analyst Workflow Depth
- Dedicated Linux reference VM benchmarks published in [docs/BENCHMARKS.md](docs/BENCHMARKS.md).
- Real 9-surface UI screenshots, 20-second demo GIF, and 5-minute walkthrough video.
- Sigma rule-pack import and ATT&CK coverage reporting tied to offline synthetic harnesses.
- Expanded dashboard accessibility, keyboard navigation, and `phantomnet-cli doctor --json`.

## `v0.3` — Production Hardening & Ecosystem
- Secrets encrypted at rest (AES-256-GCM) with refusal-to-start when sealed data exists without a key.
- Team-scale RBAC hardening, optional 2FA/OIDC, and full event search/query exports.
- Validated lab-only endpoint response bridge (EDR/osquery/Wazuh) gated behind explicit operator enablement and signed approval payloads.
- Sandboxed plugin boundary for community input adapters and versioned rule packs.
