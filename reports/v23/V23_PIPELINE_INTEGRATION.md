# PhantomNet V2.3 — Pipeline Integration

- Integrated `backend_api/traffic_intel/unified_pipeline.py` directly into existing `POST /api/platform/traffic-intelligence/replay` via an optional backward-compatible `lines_by_source` branch.
- Existing `records` + `source_format` JSON replay path remains untouched.
- Empty `lines_by_source` returns HTTP `422`.
- Parses SSH `auth.log`, Windows `pfirewall.log`, Zeek JSON `conn`/`dns`, and HTTP access logs into `SyntheticTrafficEventInput` objects and persists via existing `ingest_synthetic_events(...)`.
- Preserves deterministic `event_id` deduplication, HMAC-SHA256 `account_token` pseudonymization (`PHANTOMNET_ACCOUNT_TOKEN_HMAC_KEY`), explicit `skipped_count` for malformed lines, tenant isolation, and `enforcement_enabled=false`.
