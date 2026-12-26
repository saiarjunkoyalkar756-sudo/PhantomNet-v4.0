# PhantomNet

> **ARTEX automates the attack; PhantomNet governs the defense.**
>
> Self-hosted, open-source, composable SOC platform with canonical event ingestion, MITRE-aligned detection, correlation, case management, and human-approved, HMAC-signed, fail-closed response.

[![CI](https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0/actions/workflows/security-invariants.yml/badge.svg)](https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0/actions/workflows/security-invariants.yml)
[![Release](https://img.shields.io/badge/release-v0.1.0-blue)](https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0/releases/tag/v0.1.0)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Docker Pulls](https://img.shields.io/badge/docker%20pulls-ghcr.io-blue)](https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0/pkgs/container/phantomnet-backend)
[![Security Policy](https://img.shields.io/badge/security-disclosure%20policy-informational)](SECURITY.md)

> **Honest scope:** All evaluations currently committed in this repository are **offline, synthetic, or Docker-lab dry-run** validations ([BENCHMARKS.md](docs/BENCHMARKS.md)). All four live containment adapters remain **disabled by default**.

## Demo & Screenshots

> **20-second Demo GIF slot:** Drop `docs/screenshots/demo.gif` here after running [scripts/record_demo.md](scripts/record_demo.md).

| Surface | Slot | Surface | Slot |
|---|---|---|---|
| 1. Overview & KPI Banner | `docs/screenshots/01-overview.png` | 2. Alert Triage Queue | `docs/screenshots/02-alert-queue.png` |
| 3. Evidence Explorer | `docs/screenshots/03-evidence-explorer.png` | 4. Attack-Chain / Graph | `docs/screenshots/04-attack-graph.png` |
| 5. Nine-Agent Investigation | `docs/screenshots/05-nine-agent-hub.png` | 6. QA Challenge & Consensus | `docs/screenshots/06-qa-consensus.png` |
| 7. Analyst Copilot & Notes | `docs/screenshots/07-analyst-copilot.png` | 8. Governed Approval Gate | `docs/screenshots/08-approval-gate.png` |
| 9. HMAC Audit Verification | `docs/screenshots/09-audit-chain.png` | — | See [capture guide](docs/screenshots/README.md) |

## Quick Start in 60 Seconds (Community Profile)

```bash
git clone https://github.com/saiarjunkoyalkar756-sudo/PhantomNet-v4.0.git
cd PhantomNet-v4.0

# Generates fresh random secrets into deploy/community/.env (mode 0600),
# keeps all response adapters disabled, starts PostgreSQL-first stack, waits for /health.
./install.sh
```

Or run the community Compose file directly after copying [deploy/community/.env.example](deploy/community/.env.example):

```bash
docker compose -f deploy/community/docker-compose.yml up -d
```

Optional profiles: `--profile worker`, `--profile streaming` (Redpanda), `--profile neo4j`. Full guide: [docs/OPEN_SOURCE_SELF_HOSTING.md](docs/OPEN_SOURCE_SELF_HOSTING.md).

## What PhantomNet Is NOT

- **Not an attack tool:** No offensive scanning, exploitation, credential guessing, wordlists, or reverse-engineering tooling. ARTEX automates the attack; PhantomNet governs the defense.
- **Not vendor lock-in:** Self-hosted on PostgreSQL-first Docker Compose with inspectable rules, APIs, and append-only audit chains.
- **Not a drop-in replacement for a full commercial SIEM/EDR:** Positioned as an evidence-bound investigation and governed-response layer you can pair with tools like Wazuh ([Wazuh guide](docs/WAZUH_INTEGRATION_AND_MIGRATION_GUIDE.md)).

## Comparison (Evidence-Based Only)

| Capability | PhantomNet | Wazuh | Elastic Security | Splunk |
|---|---|---|---|---|
| Self-hosted, no mandatory cloud | Yes ([compose](deploy/community/docker-compose.yml)) | Yes | Yes (heavier stack) | Commercial / heavy |
| Detection evidence bound to canonical events | Native ([unified_pipeline.py](backend_api/traffic_intel/unified_pipeline.py)) | Rules + alerts | Detection rules | Index + SPL |
| Governed, fail-closed response with HMAC audit | Native invariant ([dry-run](scripts/run_wazuh_governed_response_dry_run.py)) | Active response | OSQuery / workflows | SOAR add-on |
| Built-in synthetic validation harness | Native ([evaluate_v07_independent.py](scripts/evaluate_v07_independent.py)) | No | No | No |
| Default profile footprint | PostgreSQL-first laptop class | Manager + agents | Elastic stack | Enterprise cluster |

Full analysis & PR-correction invitation: [docs/COMPARISON.md](docs/COMPARISON.md) and [docs/PHANTOMNET_SOC_SIEM_COMPARISON.md](docs/PHANTOMNET_SOC_SIEM_COMPARISON.md).

## Architecture

```text
Exported logs / Wazuh forwarders / synthetic replay
                      │
                      ▼
  Canonical event schema & HMAC pseudonymization
                      │
                      ▼
  Detection & correlation (PostgreSQL-first;
        optional Redpanda & Neo4j profiles)
                      │
       ┌──────────────┴──────────────┐
       ▼                             ▼
Nine-agent investigation,    Evidence & attack-path
QA challenge & consensus     context graph
       │
       ▼
Governed response (fail-closed)
approval → HMAC-signed audit → adapter → verify / rollback
       │
       ▼
React/Vite SOC dashboard & operator portal
```

## Contributing (TL;DR)

1. Read the 15-minute setup & 4 review-law security invariants in [CONTRIBUTING.md](CONTRIBUTING.md).
2. Pick a starter task from [docs/ISSUE_SEEDS.md](docs/ISSUE_SEEDS.md).
3. Run local checks: `python3 scripts/check_security_invariants.py` and the relevant pytest / frontend gates.
4. Open a PR using [.github/PULL_REQUEST_TEMPLATE.md](.github/PULL_REQUEST_TEMPLATE.md).

See [docs/README.md](docs/README.md) for the complete 6-section documentation hub and [docs/REPO_GO_LIVE_CHECKLIST.md](docs/REPO_GO_LIVE_CHECKLIST.md) for owner launch steps.

## Security & Governance

- [SECURITY.md](SECURITY.md) — private vulnerability reporting & SLA targets
- [docs/threat-model.md](docs/threat-model.md) — 5-band STRIDE pass, adversaries, mitigation-to-test map
- [docs/SECURITY_INCIDENT_KIT.md](docs/SECURITY_INCIDENT_KIT.md) — advisory template & emergency playbooks
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) · [GOVERNANCE.md](GOVERNANCE.md) · [SUPPORT.md](SUPPORT.md) · [CHANGELOG.md](CHANGELOG.md)
- License: [MIT](LICENSE) (accepted in [ADR-0001](docs/adr/0001-license-decision.md))
