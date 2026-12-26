# Monitoring Readiness Architecture Assessment

- **Scope:** Offline architecture audit only. Zero live sensors, zero packet capture, zero VPS/network connections.

## Distinction of Operational Levels
| Level | Status in PhantomNet |
|---|---|
| **Offline replay** | **Implemented & tested** (`POST /api/platform/traffic-intelligence/replay`, `unified_pipeline.py` raw parsers for SSH `auth.log`, Windows `pfirewall.log`, Zeek JSON, HTTP logs). |
| **Synthetic streaming simulation** | **Partial** (optional Redpanda profile in `deploy/community/docker-compose.yml`; resilience stress runner for synthetic events). |
| **Architecture readiness** | **Documented & modular** (tenant-scoped event contracts, SHA-256 deduplication, HMAC-SHA256 `account_token` pseudonymization, safe timestamp parsing). |
| **Authorized live monitoring** | **NOT IMPLEMENTED / NOT VALIDATED** by this milestone. |

## Verified Controls & Recent Hardening
- Overflow / infinite numeric guards added in `backend_api/traffic_intel/unified_pipeline.py` (`_normalize_zeek_ts`, `_safe_int`) and `422` `ValueError` guard in `replay_offline_logs_route` (`7e7e911`).
- Deterministic deduplication & provenance tracking present across unified pipeline and V0.7 trust checks.
- Legacy + relational `InvestigationRepository.list_reports()` pagination dedupe verified consistent even with divergent `created_at` timestamps (`7e7e911`).

## Remaining Monitoring Readiness Gaps
1. Continuous sensor ingestion health/lag/dropped-event dashboards against live streams are unvalidated.
2. Backpressure, dead-letter queue replay, and multi-day retention compaction have not been load-tested on PostgreSQL 16.
3. Written authorization allowlist enforcement for live monitoring targets is a prerequisite before any future sensor pilot.
4. `evaluate_v05_suite.py` requires manual `PYTHONPATH=.` (missing `_bootstrap` import).
