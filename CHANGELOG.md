# Changelog

All notable changes to PhantomNet will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-26

### Added
- **P0 Governance & Identity Reset (`a194c3d`, `6ca6550`, `4f51474`, `d29bd2d`):**
  - Rewrote `README.md` v3 with mirror positioning, 60-second quick start, 9 screenshot slots, and evidence-based comparison table.
  - Upgraded `CONTRIBUTING.md` (15-minute setup + 4 review-law security invariants), `SECURITY.md` (private reporting & SLA targets), `CODE_OF_CONDUCT.md` (escalation path), and `SUPPORT.md`.
  - Added `GOVERNANCE.md`, `ROADMAP.md`, `.github/CODEOWNERS`, `docs/adr/0001-license-decision.md` (Accepted: MIT), `docs/adr/0002-module-boundaries.md`, `docs/SECURITY_INCIDENT_KIT.md`, `docs/ISSUE_SEEDS.md`, and `docs/REPO_GO_LIVE_CHECKLIST.md`.
- **P1 Distribution & Operations Triad (`a194c3d`, `6ca6550`, `15cd1df`, `4f51474`):**
  - Added `install.sh`, `update.sh`, `backup.sh`, `phantomnet-cli` (`health` + redacted `doctor`), `scripts/check_security_invariants.py`, `scripts/release_preflight.sh`, and `RELEASE_NOTES_v0.1.0.md`.
  - Added `.github/workflows/release.yml`, `.github/workflows/security-invariants.yml`, `.github/workflows/ci-hardening.yml`, `.github/workflows/verify-install.yml`, and `.github/workflows/verify-release.yml`.
- **P2 Proof, Threat Model & Comparison (`a194c3d`, `4f51474`):**
  - Added `docs/threat-model.md`, `docs/BENCHMARKS.md`, `docs/BENCHMARK_RUNBOOK.md`, `docs/COMPARISON.md`, `scripts/capture_screenshots.sh`, and `scripts/record_demo.md`.
- **V2.4 Relational Investigation Repository & Overflow Guards (`7e7e911`):**
  - Added `backend_api/runtime/investigation_repository.py`, `analyst_workflow.py`, `decision_consensus.py`, and regression tests.
  - Fixed `_normalize_zeek_ts` / `_safe_int` overflow/inf handling, added `422` `ValueError` guard on replay endpoint, and fixed legacy+new pagination dedupe.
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
