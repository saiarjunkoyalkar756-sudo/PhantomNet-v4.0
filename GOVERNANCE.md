# Governance — PhantomNet

## Project Role & Current Model

PhantomNet operates under a **maintainer-led benevolent governance model** with explicit security invariants and Architecture Decision Records (ADRs).

- **Project Maintainer:** Sai Arjun Koyalkar (`@saiarjunkoyalkar756-sudo`)
- **Decision Scope:** Roadmap sequencing, release tagging, security advisories, and ADR approval.

## How Decisions Are Made

1. **Routine changes** (docs, bug fixes, scoped tests): Reviewed via Pull Request against the four security invariants in [CONTRIBUTING.md](CONTRIBUTING.md).
2. **Architectural or breaking changes:** Proposed via an ADR in `docs/adr/` describing context, options, trade-offs, security impact, and rollback plan.
3. **Security & response-governance changes:** Require explicit maintainer review and automated tests verifying fail-closed behavior.

## Module Ownership Roadmap

As external contributors advance along the contribution ladder in [CONTRIBUTING.md](CONTRIBUTING.md), ownership delegates per area via [.github/CODEOWNERS](.github/CODEOWNERS):

- `backend_api/traffic_intel/` — Event normalization, parsers, detection rules
- `backend_api/runtime/` — Multi-agent investigation, decision quality, lifecycle
- `dashboard_frontend/` — React/Vite SOC console
- `deploy/community/` — Self-hosted compose, install/update/backup scripts

## Amending Governance

Changes to this document require a Pull Request approved by the maintainer and recorded in `CHANGELOG.md`.
