# ADR-0001: Project License Decision

- **Status:** Proposed (awaiting maintainer decision)
- **Date:** 2026-12-26
- **Context:** PhantomNet currently ships under the [MIT License](../../LICENSE) (copyright 2025 Sai Arjun Koyalkar). The 10/10 Master Blueprint (§8.4, Table 8.1) evaluates three license options for a self-hosted, open-source defensive mirror of ARTEX-class offensive tools.

## Options Considered

| Option | Adoption Effect | Protection Effect | Fit as Defensive Mirror |
|---|---|---|---|
| **AGPL-3.0** | Slightly lower for proprietary embedders; fine for self-hosted operators | Blocks closed SaaS forks of the defense layer; strong copyleft | Recommended in blueprint for symmetric commons protection |
| **MIT (current status quo)** | Maximum permissiveness | None; a vendor can close and redistribute modified versions | Simple, lowest friction, currently active in `LICENSE` |
| **Apache-2.0 + CLA** | Corporate-friendly, explicit patent grant | Moderate; CLA enables future dual-licensing if desired | Pragmatic if commercial support entity is planned |

## Current Decision

`LICENSE` remains **MIT** unchanged until the maintainer explicitly selects a license transition.

## Consequences

- No third-party license obligation is silently altered by automated engineering tasks.
- When the maintainer decides between MIT, AGPL-3.0, or Apache-2.0 + CLA, update this ADR status to `Accepted`, update `LICENSE`, and note the change in `CHANGELOG.md` (with any required contributor relicensing notice).
