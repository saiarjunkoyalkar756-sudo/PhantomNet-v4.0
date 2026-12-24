# Unified Evidence Explorer

> **Status:** Implemented (Phase D — zero-migration reference projection over existing PostgreSQL tables).

## Architecture

Located in `backend_api/evidence_explorer/service.py` and exposed via `backend_api/gateway_service/evidence_routes.py`:
- Projects 9 record types into a unified `evidence_id` (`<type>:<source_ref>`) graph without duplicating underlying data:
  `synthetic_event`, `correlation`, `classification`, `agent_task`, `execution_event`, `memory_record`, `human_interaction`, `telemetry_event`, `detection_finding`.
- Includes deterministic `sha256:...` integrity metadata, provenance labels, explicit `is_synthetic` markers, and cross-entity deep links.
- Strictly tenant-scoped; Neo4j is not required.

## API Endpoints (`/api/platform/evidence`)

Static routes are registered before dynamic `/{evidence_id}` routes:
- `GET /overview` — totals by category, related task count, synthetic count, classification distribution, recent activity.
- `GET /search` — query, type filter, synthetic filter, time range, sort, pagination.
- `GET /timeline` — chronological reverse-ordered evidence view.
- `GET /graph` — tenant-scoped relationship graph (`graph_scope="unified_evidence"`), optional `focus_id` neighborhood expansion.
- `GET /{evidence_id}`, `GET /{evidence_id}/related`, `GET /{evidence_id}/provenance`.

## Dashboard (`/evidence`)

- Tabs: **Overview**, **Explorer**, **Relationship Graph**, **Timeline**.
- Clicking any record opens the detail panel showing provenance, source reference, integrity hash, deep link, and connected evidence items.
- Zero fabricated counts or mock evidence in authenticated mode.

## Limitations

- Projection is computed per request bounded by `max_per_table=100` to avoid migrations during alpha.
- Large tenants (>100 records per category) will later benefit from indexed SQL search or a dedicated materialized evidence index.
