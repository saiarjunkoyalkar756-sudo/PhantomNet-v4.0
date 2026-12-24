# Unified Dashboard (`/overview`)

> **Status:** Implemented (Phase F).

## Data Sources & Honesty Guarantee

In authenticated mode, `OverviewPage.jsx` loads all panels in parallel via `Promise.allSettled(...)` so an unavailable optional module never breaks the dashboard or falls back to fake values:

| Metric / Panel | API Endpoint | Source / Label |
| --- | --- | --- |
| Active / Completed / Failed Tasks | `GET /api/platform/tasks` | Live PostgreSQL `task_sessions` |
| Active Agents | `GET /api/platform/agents` | Live PostgreSQL `agent_definitions` |
| Recent Sessions | `GET /api/platform/agent-sessions` | Live PostgreSQL `agent_sessions` |
| Recent Events | `GET /api/platform/events` | Append-only `execution_events` |
| Configured Providers | `GET /api/platform/providers/status` | Secret-free configuration status only |
| Synthetic Traffic Events | `GET /api/platform/traffic-intelligence/overview` | **Synthetic Data Only** (Phase C) |
| Evidence Records | `GET /api/platform/evidence/overview` | Unified reference projection (Phase D) |
| Pending Decisions & Simulated Outcomes | `GET /api/platform/decisions/overview` | **Simulation Only** (Phase E) |

## Failure & Demo-Mode Isolation

- Partial module failure shows an explicit warning banner and displays `Unavailable` instead of placeholder numbers.
- Demo fixtures and trend charts appear **only** when `demoMode` is enabled.
- Stale requests are ignored on unmount via cancellation flags.
- No API keys, tokens, or credentials are displayed anywhere on the dashboard.
