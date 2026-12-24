# PhantomNet Phase W Architecture — Multi-Agent Role Registry & Controlled Delegation

## Overview
Phase W introduces a tenant-isolated, bounded multi-agent coordination layer on top of PhantomNet's existing `TaskSessionRow`, `GraphNodeRow`, `ExecutionEventRepository`, and `observability` primitives — requiring **zero database migrations**.

All defence-oriented roles remain strictly **evidence-first and simulation-only** (`simulation_only = true`, `can_self_approve = false`). No live network surveillance, operational attack execution, or automated enforcement is implemented.

## Components

### W1 — Agent Role Registry (`backend_api/runtime/multi_agent.py`)
- Persisted in `graph_nodes` under `graph_scope="agent_role_registry"` and `node_type="agent_role"`.
- Supports built-in immutable roles plus tenant-scoped custom versioned roles.
- Lifecycle states: `draft`, `active`, `paused`, `deprecated`, `archived`.
- Built-in roles cannot be overwritten by tenant registration requests.

### W2 — Controlled Delegation
- `DelegationPolicy` enforces:
  - `max_depth` (default `3`, hard cap `6`)
  - `max_children_per_parent` (default `8`, hard cap `25`)
  - `max_tokens_per_child` & `max_duration_sec` clamped to parent remaining budget
  - `require_authorized_edge = True` (source role must list target role in `allowed_delegate_roles`)
- Cycle prevention blocks delegating back to any role already in `role_chain`.
- Idempotency key deduplicates repeated delegation calls scoped to `(tenant_id, parent_task_id)`.
- Creates real child `TaskSessionRow` rows (`status="pending"`, `agent_key=to_role`) inheriting `trace_id`.
- `cancel_delegation_tree` propagates cancellation across the root task and all non-terminal descendants with append-only `ExecutionEventRow` records.

### W3 — Structured Agent Communication
- Persisted in `graph_nodes` under `graph_scope="agent_message"`.
- Supported message types: `request`, `response`, `finding`, `handoff`, `failure`, `escalation`.
- Trace ID propagated from task checkpoint; payloads scrubbed via `scrub_trace_payload`.
- `hop_count` guard (`max_hops=8`, hard cap `12`) prevents uncontrolled recursive message loops.

### W4 — Specialized Built-in Agent Roles
1. `orchestrator`
2. `planner`
3. `intelligence`
4. `investigation`
5. `evidence`
6. `risk_analysis`
7. `policy_evaluation` (human approval required, no self-approval)
8. `recovery_planning` (human approval required, no self-approval)
9. `knowledge_management`
10. `quality_assurance`
11. `reporting`

### W5 — Governance & API Endpoints (`backend_api/gateway_service/platform_routes.py`)
- `GET /api/platform/multi-agent/roles` (`alerts:read`)
- `POST /api/platform/multi-agent/roles` (`cases:write`)
- `GET /api/platform/multi-agent/delegations` (`alerts:read`)
- `POST /api/platform/multi-agent/delegations` (`cases:write`)
- `POST /api/platform/multi-agent/delegations/{root_task_id}/cancel` (`cases:write`)
- `GET /api/platform/multi-agent/messages` (`alerts:read`)
- `POST /api/platform/multi-agent/messages` (`cases:write`)

### W6 — Multi-Agent Workspace UI (`dashboard_frontend/src/pages/MultiAgentWorkspacePage.jsx`)
- Route: `/multi-agent` (sidebar link under `Agents & Graphs`).
- Tabs: **Role Registry**, **Delegations**, **Agent Messages**.
- Displays real backend data only with honest empty/error states and a `Simulation-Only` badge.
