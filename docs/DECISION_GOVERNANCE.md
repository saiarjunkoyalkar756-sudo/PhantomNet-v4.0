# Decision Governance & Simulated Response Outcomes

> **Status:** Implemented (Phase E — simulation only, zero live enforcement).
> **Safety boundary:** No shell execution, network calls, firewall rules, or real-world blocking actions are performed. Every simulated outcome strictly sets `is_simulated = true` and `enforcement_executed = false`.

## Architecture

Located in `backend_api/governance/`:
- `models.py` — 10-state decision machine (`proposed`, `evaluating`, `awaiting_approval`, `approved`, `rejected`, `simulated`, `completed`, `expired`, `cancelled`, `failed`) with strict transition validation.
- `policy.py` — Deterministic policy engine (`governance-policy-v1.0`): denies high-impact proposals lacking evidence (`pol-evidence-required`), gates high-impact/review/low-confidence proposals on explicit human approval (`pol-human-approval-gate`), and allows simulated acknowledgement for low-risk high-confidence proposals (`pol-low-risk-ack`).
- `simulator.py` — Harmless simulation-only outcome generator.
- `store.py` — Zero-migration persistence reusing PostgreSQL `graph_nodes` (`graph_scope="governance_decisions"`, `node_type="decision"`) and append-only `execution_events`. Optimistic `version` checks prevent duplicate/concurrent approvals; self-approval by proposing AI agents is blocked (`403`).

## API Endpoints (`/api/platform/decisions`)

- `GET /overview` · `GET /policies` · `GET /simulations`
- `POST ""` · `GET ""` · `GET /{decision_id}`
- `POST /{decision_id}/evaluate`
- `POST /{decision_id}/approve` · `POST /{decision_id}/reject` · `POST /{decision_id}/clarify` · `POST /{decision_id}/cancel`
- `POST /{decision_id}/simulate`

## Dashboard (`/decisions`)

Tabs: **Overview**, **Decision Explorer**, **Approval Center**, **Simulation History** — with prominent **Simulation Only** badge, policy evaluation panel, reviewer comment box, evidence links (`/evidence`), and simulated outcome display.

## Limitations

- Single-node persistence via `graph_nodes`; dedicated indexed governance tables can be considered if volume warrants a migration.
- No live external response or enforcement integrations.
