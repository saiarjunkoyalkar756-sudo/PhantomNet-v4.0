# PhantomNet V0.4.2 — API Integration Report

Endpoints added/verified on `backend_api/gateway_service/traffic_intel_routes.py`:
- `POST /api/platform/traffic-intelligence/replay` (commits transaction, rejects empty batch with HTTP `422`)
- `POST /api/platform/traffic-intelligence/core/analyze` (runs V0.4.1 9-agent core, persists run, HTTP `201`)
- `GET /api/platform/traffic-intelligence/core/runs` (lists tenant-scoped persisted runs, paginated `limit 1..100`, HTTP `200`)
- `POST /api/platform/traffic-intelligence/intrusion/analyze` (Stage 5 multi-domain detector endpoint)
- `POST /api/platform/traffic-intelligence/ssh/analyze`, `GET /ssh/incidents`, `review`, `simulate`, `rollback`, `audit`

All endpoints enforce RBAC (`alerts:read` / `cases:write`), strict tenant isolation, and `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`.
