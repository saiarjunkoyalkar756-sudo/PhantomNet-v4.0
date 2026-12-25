# PhantomNet — Integration Gap Report

**Date:** 2026-12-25

## Closed Integration Gaps
1. **Frontend double-unwrap mismatch (P2):** Fixed across 12 components so real PostgreSQL data renders in Traffic Intelligence, Multi-Agent, Investigations, Evidence Explorer, Decisions, Defence Readiness, Evaluations, Recovery, Workers, Knowledge, Workflow Builder, and `StructuredKnowledgePanel`.
2. **HTTP `429` false logout (P1):** Fixed in `api.js` and `authStore.js`; `RATE_LIMIT_THRESHOLD` / `RATE_LIMIT_WINDOW` env-configurable in `main.py` with `Retry-After`.
3. **In-dashboard LLM provider configuration:** Added encrypted write-only `provider_config_store.py`, `openai_compatible` support, `complete_chat` fix, and full `ModelProvidersPage.jsx` UI.
4. **Unified 13-stage AI Defence Engine:** Added `ai_defence_engine.py`, API routes, end-to-end test, and `AIDefenceEnginePanel.jsx`.
5. **Broken routes & demo banners:** Fixed `/alerts` missing-table `500`, `/knowledge` → `/memory` redirect, and gated `<DemoNotice />` behind `demoMode`.

## Remaining Open Gaps
1. **Live telemetry ingestion (Level 3):** `telemetry_replication` disabled; no live EDR/SIEM/NetFlow/PCAP pipeline.
2. **Real-world autonomous enforcement (Level 3):** All containment adapters remain disabled (`enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`).
3. **HMAC containment-audit key:** `containment_audit` reports `degraded` until configured.
4. **External KMS/Vault & off-host encrypted backup upload:** Local Fernet store and local 68-table PG16 backup/restore exist; cloud KMS/Vault and off-host S3/RTO drills are pending.
5. **Protected `database.py` timezone mismatch (`AQ4-1`):** Naive vs offset-aware `Tenant.created_at` under `asyncpg`.
6. **Optional dependency monitor noise:** `health_monitor` logs periodic `KAFKA_UNAVAILABLE`/`NEO4J_UNAVAILABLE` in Postgres+Redis-only community deployments.
7. **Deferred Community Edition queues:** Generic `/findings` and cross-task `/approvals` remain honestly marked deferred.
