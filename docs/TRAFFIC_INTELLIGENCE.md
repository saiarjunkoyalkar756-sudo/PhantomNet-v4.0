# Traffic Intelligence Engine (Synthetic Data Only)

> **Status:** Implemented (Phase C prototype — offline synthetic fixtures only).
> **Non-operational boundary:** No live packet capture, network interface binding, external target probing, attack simulation, or automated blocking is performed by this module.

## Architecture

Located in `backend_api/traffic_intel/`:
- `models.py` — Strict Pydantic schemas (`extra="forbid"`) enforcing `is_synthetic: Literal[True]`.
- `pipeline.py` — Deterministic normalization (`UTC` ISO-8601, normalized IDs/protocols), time-window correlation (`source_destination_window`, `source`, `destination`), and rule-based classification (`RULE_VERSION = "traffic-rules-v1.0"`).
- `fixtures.py` — Reproducible offline dataset generator covering 5 scenarios (`normal_app_activity`, `repeated_connection_pattern`, `unusual_frequency`, `unexpected_protocol_distribution`, `mixed_activity`).
- `store.py` — Zero-migration tenant-scoped persistence reusing PostgreSQL `graph_nodes` (`graph_scope="traffic_synthetic"`), `execution_events`, `agent_sessions`, `task_sessions`, and `memory_records`.

## API Contracts (`/api/platform/traffic-intelligence`)

All endpoints require authentication, RBAC (`alerts:read` / `cases:write`), and strict `tenant_id` scoping:
- `GET /overview` — KPIs, protocol/classification distributions, processing status.
- `POST /ingest` — Batch ingestion of validated synthetic events (rejects `is_synthetic=false` with HTTP `422`).
- `POST /seed` — Load deterministic synthetic scenario fixtures.
- `POST /reset` — Delete only the tenant's synthetic event nodes (immutable `execution_events` remain).
- `GET /events` — Search, filter, sort, and paginate normalized synthetic events.
- `GET /events/{event_id}` — Single event detail and provenance.
- `GET /correlations` — Correlated groups with time windows and event IDs.
- `GET /classifications` & `GET /classifications/{classification_id}` — Rule outputs, explanations, scores, rule versions, supporting events, and linked evidence.
- `GET /evidence` — Provenance evidence records linking classifications/correlations to synthetic event IDs.
- `POST /analyze` & `GET /analyze/{task_id}` — Create and inspect a real PhantomNet task explaining a deterministic finding, saving a summary in tenant memory and separating deterministic rule output from AI explanations.

## Dashboard (`/traffic-intelligence`)

- Prominent **Synthetic Data Only** badge on every view.
- Four tabs: **Overview**, **Event Explorer**, **Correlations**, **Classifications**.
- One-click **Seed Fixture**, **Reset**, and **Analyze with Agent** actions linking directly to `/tasks/{id}`, `/memory`, and `/exploration-graph`.

## Limitations

- Deterministic rules only (`traffic-rules-v1.0`); no ML or live packet capture.
- Stored inside existing `graph_nodes` (`graph_scope="traffic_synthetic"`) to avoid schema migrations during alpha.
- Resetting synthetic demo data deletes event nodes for the tenant while preserving immutable `execution_events` and previously saved memory summaries.
