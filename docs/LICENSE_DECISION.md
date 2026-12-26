# License Decision One-Pager

> **DECISION REQUIRED: OWNER**
> Do **not** modify `LICENSE` or source file headers until the repository owner explicitly picks one option below and updates [docs/adr/0001-license-decision.md](adr/0001-license-decision.md).

## Context
PhantomNet currently ships under the **MIT License** ([LICENSE](../LICENSE), Copyright 2025 Sai Arjun Koyalkar). Because PhantomNet is positioned as the defensive opposite of AGPL-licensed offensive tooling (`ARTEX`), the owner must explicitly decide whether to keep permissive MIT licensing or adopt copyleft / Apache+CLA.

## Comparison Table

| Dimension | MIT (current status quo) | AGPL-3.0 | Apache-2.0 + CLA |
|---|---|---|---|
| **Primary goal** | Maximum adoption and zero friction for embedders and contributors | Keep SaaS forks and defensive improvements open source; mirror ARTEX's commons protection | Corporate-friendly adoption with explicit patent grant + future commercial dual-license option |
| **Copyleft risk** | None — vendors can close and sell modified copies privately | High for proprietary/SaaS embedders (must disclose source over network) | Low — permissive for users; CLA grants maintainer rights for dual-licensing |
| **Adoption friction** | Lowest (recognized everywhere, zero legal review overhead) | Moderate (fine for self-hosted ops; slows some corporate adopters) | Low-to-moderate (extra step for contributors to sign CLA) |
| **CLA operations** | None required | None required | Requires CLA bot/process + maintainer administration |
| **Fit as ARTEX defensive mirror** | Permissive; does not enforce symmetric openness | Strongest mirror symmetry | Pragmatic if commercial support company is planned |

## Options for Owner Sign-Off
1. **Option A — Keep MIT** (zero churn, fastest adoption, no relicensing needed).
2. **Option B — Switch to AGPL-3.0** (strong copyleft against closed SaaS forks; update `LICENSE` + README badge + ADR-0001).
3. **Option C — Switch to Apache-2.0 + CLA** (explicit patent grant + commercial flexibility; set up CLA workflow before accepting external PRs).

**Status:** Pending owner signature (`DECISION REQUIRED: OWNER`).
