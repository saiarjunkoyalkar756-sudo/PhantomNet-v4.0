# Memory & Graphs Guide

## Persistent Memory
- Backed by PostgreSQL (`memory_records`) with tenant isolation (`GET/POST/PATCH/DELETE /api/platform/memory` and `GET /api/platform/memory/search`).
- **Retrieval mode:** Deterministic keyword & tag overlap scoring (`match_mode: "keyword_and_tag"`). **It is NOT semantic/vector search** (`pgvector` is not required or enabled in this release).
- **Runtime integration:** `AutonomousPlanner` loads up to 10 recent tenant-scoped memories when planning tasks.

## Dual Graph Explorer
- Default durable backend: **PostgreSQL** (`PostgresTenantGraphStore` using `graph_nodes`, `graph_edges`, `graph_anchors` with composite tenant/scope foreign keys).
- Neo4j is optional (`--profile neo4j`, `PHANTOMNET_GRAPH_BACKEND=neo4j`).
- `/exploration-graph` provides both interactive **D3 Graph** mode and an accessible **List** (`<table>`) mode with search, filtering, and provenance detail inspection.
- `/evidence` provides the **Unified Evidence Explorer** (Phase D) projecting synthetic traffic events, correlations, classifications, agent tasks, execution events, memory records, and human interactions via reference-only links (`docs/EVIDENCE_EXPLORER.md`) with zero duplicate storage.
