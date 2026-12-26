# ADR-0001: Project License Decision

- **Status:** Accepted
- **Date:** 2026-12-26
- **Decision:** `MIT`
- **Decider:** Repository Owner (`Sai Arjun Koyalkar`, `@saiarjunkoyalkar756-sudo`)
- **Context:** PhantomNet was evaluated against three license options in [docs/LICENSE_DECISION.md](../LICENSE_DECISION.md): MIT, AGPL-3.0, and Apache-2.0 + CLA.

## Options Considered

| Option | Adoption Effect | Protection Effect | Fit as Defensive Mirror |
|---|---|---|---|
| **AGPL-3.0** | Slightly lower for proprietary embedders; fine for self-hosted operators | Blocks closed SaaS forks of the defense layer; strong copyleft | Recommended in blueprint for symmetric commons protection |
| **MIT (Selected)** | Maximum permissiveness | None; a vendor can close and redistribute modified versions | Simple, lowest friction, zero relicensing churn |
| **Apache-2.0 + CLA** | Corporate-friendly, explicit patent grant | Moderate; CLA enables future dual-licensing if desired | Pragmatic if commercial support entity is planned |

## Decision & Rationale

The owner selected **MIT** to minimize adoption and contributor friction while preserving full openness across the existing codebase.

## Consequences

- `LICENSE` carries canonical MIT text with `Copyright (c) 2026 Sai Arjun Koyalkar`.
- Load-bearing entrypoint, runtime, CLI, and lifecycle scripts carry `SPDX-License-Identifier: MIT`.
- No CLA bot or contributor relicensing step is required.
