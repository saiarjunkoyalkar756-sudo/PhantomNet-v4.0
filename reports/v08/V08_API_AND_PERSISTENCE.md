# PhantomNet V0.8 — API & Persistence

- **Zero new database migrations.** Reuses existing `GraphNodeRow` scopes (`v06_decision_report`, `v05_investigation_report`) and `ExecutionEventRepository`.
- **Zero duplicate backend routes.** Reuses `GET /api/platform/traffic-intelligence/v06/reports` (`limit`/`offset`, tenant-scoped), `POST /v06/analyze`, and `GET /v05/reports`.
- **Safety posture preserved:** `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false`.
