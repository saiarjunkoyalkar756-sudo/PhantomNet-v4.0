# PhantomNet

> Self-hosted, open-source SOC with evidence-bound detection and governed, fail-closed response — the defensive mirror of autonomous red-team platforms.

[![CI](https://img.shields.io/badge/CI-workflow%20configured-blue)](.github/workflows/ci.yml)
[![Release](https://img.shields.io/badge/release-v0.1.0--draft-lightgrey)](CHANGELOG.md)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Security Policy](https://img.shields.io/badge/security-disclosure%20policy-informational)](SECURITY.md)
[![Docs](https://img.shields.io/badge/docs-repository%20docs-blue)](docs/ARCHITECTURE.md)

PhantomNet is a composable, self-hosted security operations platform for engineering and security teams who want inspectable detections, canonical evidence lineage, and human-governed response without vendor lock-in. Every detection binds to canonical event references and MITRE ATT&CK evidence; high-impact response actions (`block`, `isolate`, `terminate`) require human approval and HMAC-signed audit records, and **fail closed** if either is missing or invalid.

> **Status note (honest scope):** All validation currently committed in this repository is offline, synthetic, or Docker-lab dry-run validation. Live containment adapters remain **disabled by default**. See [Claims Policy & Scope](#scope-and-honest-claims).

## The Mirror (Positioning)

| Red side (ARTEX-class offensive automation) | Blue side (PhantomNet) |
|---|---|
| Planner dispatches intents | Correlation engine evaluates versioned rules ([docs](docs/governed-correlation-engineering.md)) |
| Workers run real tools | Specialist agents & governed BAS scenarios run in controlled scope ([docs](docs/PHASE_5_ANALYST_OPERATIONS.md)) |
| Findings bind request/response proof | Detections bind canonical events and MITRE evidence ([docs](docs/PHASE_4_EVIDENCE_INTEGRATION.md)) |
| Interception gate approves commands | Approval gate signs containment requests ([docs](docs/PHASE_6_GOVERNED_RESPONSE_READINESS.md)) |
| Exploration / asset graph tracks state | Evidence graph + optional Neo4j profile track lineage ([docs](docs/ARCHITECTURE.md)) |
| Noise governor paces targets | Bounded alert suppression paces analysts ([docs](docs/governed-correlation-engineering.md)) |

## Quick Start (Community Profile — 15 Minutes)

> **Prerequisites:** Linux/WSL2/macOS with Docker Engine + Compose v2 and `openssl`.

```bash
git clone https://github.com/saiarjunkoyalkar756-sudo/Phantomnet.git
cd Phantomnet

# Generates fresh secrets into .env (mode 0600), keeps response adapters disabled,
# starts PostgreSQL-first community compose, and waits for healthchecks.
./install.sh

# Or inspect / run the Compose profile directly:
cp deploy/community/.env.example deploy/community/.env
# edit deploy/community/.env with strong random values
docker compose -f deploy/community/docker-compose.yml --env-file deploy/community/.env up -d --build
```

Optional additive profiles (never required for the default laptop-class install):
- `--profile worker` — dedicated PostgreSQL-backed durable worker
- `--profile streaming` — Redpanda Kafka-compatible broker
- `--profile neo4j` — optional Neo4j graph backend (`PHANTOMNET_GRAPH_BACKEND=neo4j`)

See [deploy/community/docker-compose.yml](deploy/community/docker-compose.yml) and [docs/OPEN_SOURCE_SELF_HOSTING.md](docs/OPEN_SOURCE_SELF_HOSTING.md) for details.

## What You Get (Proof-Linked Capabilities)

| Capability | Proof / Reference | Current Validation Label |
|---|---|---|
| Canonical event pipeline & raw-log parsers (SSH, Windows firewall, Zeek, HTTP) | [unified_pipeline.py](backend_api/traffic_intel/unified_pipeline.py), [EVENT_BUS_SCHEMA.md](docs/EVENT_BUS_SCHEMA.md) | Unit & replay-contract tested (synthetic) |
| Detection with MITRE-aligned evidence & correlation | [governed-correlation-engineering.md](docs/governed-correlation-engineering.md) | Isolated pytest tested (synthetic) |
| Nine-agent decision quality, independent QA challenge & consensus | [v06_decision_quality.py](backend_api/runtime/v06_decision_quality.py), [evaluate_v07_independent.py](scripts/evaluate_v07_independent.py) | `14/14` independent synthetic eval |
| Analyst notes, append-only lifecycle governance & copilot | [V1.2–V1.5 tests](tests/test_v15_orchestration.py) | Isolated pytest tested (synthetic) |
| Governed response: approval → HMAC-signed audit → simulate/verify → rollback | [PHASE_6_GOVERNED_RESPONSE_READINESS.md](docs/PHASE_6_GOVERNED_RESPONSE_READINESS.md), [dry-run](scripts/run_wazuh_governed_response_dry_run.py) | Fail-closed dry-run validated (adapters disabled) |
| Wazuh telemetry pilot & governed response bridge | [WAZUH_INTEGRATION_AND_MIGRATION_GUIDE.md](docs/WAZUH_INTEGRATION_AND_MIGRATION_GUIDE.md) | Dry-run / lab manifest documented |
| AWS Security Group containment adapter | [aws-security-group-containment.md](docs/aws-security-group-containment.md) | LocalStack-oriented test coverage (disabled by default) |
| Operator UI (React + Vite SOC dashboard) | [dashboard_frontend/](dashboard_frontend/) | ESLint, Vitest & Vite build verified |
| Public site & operator portal (Next.js) | [phantomnet-website/](phantomnet-website/) | Separate workspace; see [ADR-0002](docs/adr/0002-module-boundaries.md) |

## Safe Use Notice

BAS simulators, detection replay harnesses, and governed-response workflows must be run **only against systems you own or are explicitly authorized to test**. All live containment adapters (`endpoint_containment`, `aws_security_group_containment`, `wazuh_active_response`, `telemetry_replication`) remain **disabled by default**.

## Architecture

```text
Endpoint agents / exported logs / Wazuh forwarders / synthetic replay
                              │
                              ▼
         Canonical event schema & HMAC pseudonymization
                              │
                              ▼
       Detection & correlation engine (PostgreSQL-first;
             optional Redpanda & Neo4j profiles)
                              │
               ┌──────────────┴──────────────┐
               ▼                             ▼
   Nine-agent investigation,        Asset, evidence &
   QA challenge & consensus         attack-path context
               │
               ▼
   Governed response workflow (fail-closed)
   approval → HMAC-signed audit → adapter → verify / rollback
               │
               ▼
     React/Vite SOC dashboard & operator portal
```

Deep dives:
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- [docs/threat-model.md](docs/threat-model.md)
- [docs/BENCHMARKS.md](docs/BENCHMARKS.md)
- [docs/COMPARISON.md](docs/COMPARISON.md)

## Validation Workflows (Exact Commands)

| Workflow | Command | What it proves |
|---|---|---|
| Core regression suite | `python3 -m pytest -q -p no:cacheprovider` | Isolated unit, contract, API, schema & governance tests |
| Independent V0.7 synthetic eval | `python3 scripts/evaluate_v07_independent.py` | Decision-quality & evidence-reference integrity (`synthetic_only: true`) |
| Canonical SOC benchmark | `python3 scripts/benchmark_canonical_soc.py` | SQLite-only ingestion/detection/audit timing (simulated adapter) |
| Resilience stress runner | `python3 scripts/run_resilience_stress.py --events 500` | Synthetic idempotency & alert invariants without live execution |
| Wazuh governed dry-run | `python3 scripts/run_wazuh_governed_response_dry_run.py` | Approval, signed receipt, release & HMAC audit verification |
| Frontend quality gate | `cd dashboard_frontend && npm run lint && npx vitest run --testTimeout=15000 && npm run build` | ESLint, Vitest unit/component suite & production bundle |
| Docker recovery validation | `./scripts/run_docker_recovery_validation.sh` | Ephemeral broker/PostgreSQL restart & fail-closed checks (Docker host) |

## Configuration

See [deploy/community/.env.example](deploy/community/.env.example) for all community-profile variables. Key invariants:
- `PN_RESPONSE_ADAPTERS=disabled` — all live adapters off by default
- `PN_APPROVAL_REQUIRED=block,isolate,terminate` — keep enabled
- `PN_UPDATE_CHECK=off` — no outbound telemetry by default
- `PHANTOMNET_GRAPH_BACKEND=postgres` — PostgreSQL-first default (`neo4j` optional)

## Upgrading, Backups & Restore

- **Install:** `./install.sh` (creates `0600` `.env`, never prints DB/HMAC secrets)
- **Upgrade:** `./update.sh` (pulls pinned images, validates PostgreSQL major version, runs migrations on start, verifies health)
- **Backup:** `./backup.sh` (timestamped `pg_dump` + encrypted/env key bundle reminder + rotation; pass `--with-data` to archive volumes)

> **Critical backup rule:** A database dump alone cannot decrypt sealed provider or secret values. Always back up the `.env` / key material alongside `pg_dump` in a separate encrypted store.

## Scope and Honest Claims

- PhantomNet **does not** claim to replace a full commercial SIEM, EDR, or SOAR suite.
- Performance and evaluation numbers published in [docs/BENCHMARKS.md](docs/BENCHMARKS.md) always disclose the exact hardware, profile, workload, and script.
- Unvalidated live capabilities are explicitly labeled as such; synthetic evaluation does **not** prove real-world detection accuracy.

## Roadmap

- **P0 — Identity, Governance & Claims Reset:** README v2, governance files, ADRs, changelog format.
- **P1 — Distribution & Operations Triad:** Community compose, `install.sh`, `update.sh`, `backup.sh`, release workflow with SBOM/SHA256SUMS/provenance.
- **P2 — Proof & Demo:** Threat model, reproducible benchmarks, honest comparison matrix, demo pack & screenshots.
- **P3 — Community:** Discussions, Discord, good-first-issue pipeline, Sigma import.
- **P4 — Depth:** Validated EDR/osquery/Wazuh isolation path, event search, RBAC + 2FA, air-gap bundle.
- **P5 — Ecosystem:** Sandboxed plugin SDK & reviewed rule packs.

## Contributing & Security Invariants

See [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [GOVERNANCE.md](GOVERNANCE.md), [SUPPORT.md](SUPPORT.md), and [SECURITY.md](SECURITY.md).

All pull requests must preserve these four invariants:
1. No code path may bypass human approval gates for high-impact actions.
2. No adapter failure may be silently converted into a containment success.
3. No secret may be hardcoded or logged.
4. Changes to response-governance modules require automated tests in the same PR.

## License

Licensed under the [MIT License](LICENSE) (status quo). License options including AGPL-3.0 mirror symmetry are recorded for maintainer decision in [ADR-0001](docs/adr/0001-license-decision.md).
