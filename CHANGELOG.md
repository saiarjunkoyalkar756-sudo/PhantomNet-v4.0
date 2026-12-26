# Changelog

All notable changes to PhantomNet will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **P0 Governance & Identity Reset (Blueprint §8, Appendix A):**
  - Rewrote `README.md` v2 with mirror positioning table, proof-linked capabilities, honest validation labels, and exact commands.
  - Upgraded `CONTRIBUTING.md` (contribution ladder + 4 CI-reviewable security invariants), `SECURITY.md` (private advisory reporting, acknowledgement/fix targets), `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1), and `SUPPORT.md`.
  - Added `GOVERNANCE.md`, `.github/CODEOWNERS`, `docs/adr/0001-license-decision.md`, `docs/adr/0002-module-boundaries.md`, and `docs/SECURITY_INCIDENT_KIT.md`.
- **P1 Distribution & Operations Triad (Blueprint §7, Appendix C):**
  - Added `install.sh` (non-root check, Docker/Compose v2 detection, `openssl` secret generation, `0600` `.env`, one-time claim token output only, readiness wait).
  - Added `update.sh` (pinned image pull, PostgreSQL major-version pre-flight, restart-is-upgrade check, health probe).
  - Added `backup.sh` (timestamped `pg_dump` with rotation, explicit key-bundle restore warning, optional `--with-data`).
  - Added `.github/workflows/release.yml` sketch (multi-arch GHCR build, CycloneDX SBOM, `SHA256SUMS`, build provenance attestation, anonymous pull check, fresh-install smoke test).
  - Annotated `deploy/community/.env.example` with governance and privacy invariants (`PN_RESPONSE_ADAPTERS=disabled`, `PN_APPROVAL_REQUIRED=block,isolate,terminate`, `PN_UPDATE_CHECK=off`).
- **P2 Proof, Threat Model & Comparison (Blueprint §9.2, §10.2–10.3):**
  - Added `docs/threat-model.md` (5-band STRIDE pass, asset inventory, adversary classes, mitigation-to-test map).
  - Added `docs/BENCHMARKS.md` (reproducible benchmark catalog with hardware/workload disclosure and harness links).
  - Added `docs/COMPARISON.md` (capability matrix vs. Wazuh, Elastic Security, and Security Onion plus ARTEX mirror map).
- **V2.3 Core Product Integration (`9609f65`):**
  - Wired `unified_pipeline.py` raw-log replay (`lines_by_source`) into existing `POST /api/platform/traffic-intelligence/replay`.
  - Added `OrchestrationMemoryPanel.jsx` inside `UnifiedInvestigationHub.jsx`.
- **V2.1–V2.2 Unified Pipeline & Audit (`5bdcdc9`, `1fd5bba`):**
  - Added `backend_api/traffic_intel/unified_pipeline.py` (SSH `auth.log`, Windows `pfirewall.log`, Zeek JSON `conn`/`dns`, HTTP access log parsers, SHA-256 dedupe, HMAC-SHA256 `account_token`).
  - Added whole-product integration audit reports under `reports/v22/`.
- **V1.0–V1.5 Product Experience & Governance (`0c01951`..`ff1bf58`):**
  - Shared URL investigation context across 5 workspaces, evidence completeness & analyst review notes, append-only investigation lifecycle governance, deterministic analyst copilot, explainable P1–P4 prioritization, and tenant-scoped historical memory.
- **V0.6–V0.9 Decision Quality & Independent Eval (`681a9ba`..`be3eba4`):**
  - Nine-agent decision quality engine, direct evidence-reference auditing, `scripts/evaluate_v07_independent.py` (`14/14` synthetic eval), and `UnifiedInvestigationHub.jsx`.

### Security
- Kept all four live response adapters (`endpoint_containment`, `aws_security_group_containment`, `wazuh_active_response`, `telemetry_replication`) disabled by default.
- Preserved `enforcement_enabled=false`, `is_simulated=true`, and `can_self_approve=false` across all offline validation paths.

## [0.0.0-legacy] - 2025-12-12

### Added
- Initial pre-release microservices, React/Vite dashboard, Next.js portal, endpoint agent, and Docker Compose topology (historical baseline prior to P0 reset).
