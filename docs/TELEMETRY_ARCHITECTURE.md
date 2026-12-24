# Telemetry Foundation Architecture (Phase H)

- **Module:** `backend_api/telemetry/` (`models.py`, `registry.py`, `service.py`).
- **Schema version:** `telemetry-v1.0`.
- **Persistence:** Zero migrations — reuses PostgreSQL `graph_nodes` (`graph_scope="telemetry_events"`, `node_type="telemetry_event"`).
- **Origin separation:** Explicitly tags every event with `data_origin` (`"synthetic"` vs. `"authorized_provider"`).
- **Deduplication & validation:** Deterministic SHA-256 `dedup_key` suppresses duplicate events; invalid payloads and unconfigured providers are rejected with structured reasons.
- **Provider status:** `fixture-synthetic-provider` is `ready` (offline synthetic only). `webhook-authorized`, `syslog-authorized`, and `otlp-authorized` are documented adapter contracts marked `not_configured`.
- **Frontend:** Events tab in `DefenceReadinessPage.jsx` provides paginated listing, search, data-origin filter, and loading/empty/error states. Synthetic events are visually badged and never labeled as real traffic.
