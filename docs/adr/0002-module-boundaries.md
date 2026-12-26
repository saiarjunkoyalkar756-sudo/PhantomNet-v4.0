# ADR-0002: Module Boundaries (Keep, Fold, Split, Promote)

- **Status:** Accepted (documentation baseline)
- **Date:** 2026-12-26
- **Context:** PhantomNet contains core SOC modules alongside auxiliary directories (`blockchain_layer/`, `phantomnet-website/`, `phantomnet-cli`, `features/`, and BAS simulation scripts). The Master Blueprint (Table 5.2) recommends explicit boundary decisions so the default PostgreSQL-first community install stays lean.

## Decisions

| Module / Path | Decision | Rationale & Action |
|---|---|---|
| `backend_api/runtime/`, `backend_api/traffic_intel/`, `backend_api/gateway_service/` | **Keep (Core)** | Primary SOC API, detection, nine-agent decision quality, lifecycle governance, and fail-closed audit core. |
| `dashboard_frontend/` | **Keep (Core UI)** | Primary React + Vite operator SOC dashboard. |
| `deploy/community/` | **Keep (Default Profile)** | PostgreSQL-first community self-hosted deployment profile; Redpanda and Neo4j remain optional `--profile` flags. |
| `blockchain_layer/` | **Experimental / Fold** | Not part of the default community profile or 15-minute install path. Keep isolated behind explicit documentation until a concrete operational requirement exists. |
| `phantomnet-website/` | **Separate Concern** | Treat as the marketing/portal workspace distinct from the core SOC dashboard build. |
| `phantomnet-cli` | **Keep & Extend** | Existing thin systemctl wrapper; evolve toward `health` and `doctor` diagnostic subcommands used by `install.sh` and bug reports. |
| `simulate_comprehensive_attacks.py` / BAS fixtures | **Promote to Demo Pack** | Use strictly synthetic, non-destructive fixtures as the seed for first-run demo mode and CI fresh-install smoke tests. |
| `features/` | **Core vs. Optional Profiles** | Do not auto-enable heavy or external-network features in the default community profile. |

## Consequences

- Default self-hosting stays laptop-class (PostgreSQL + backend + dashboard; optional Redis/worker/streaming/neo4j profiles documented explicitly).
- Contributors know which modules are release-blocking core vs. experimental/optional.
