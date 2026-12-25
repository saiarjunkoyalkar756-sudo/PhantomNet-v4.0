# PhantomNet V1.1 — API Compatibility

- **Zero backend API changes, zero new routes, zero database migrations.**
- Reuses existing tenant-scoped, capability-guarded endpoints:
  - `GET /api/platform/traffic-intelligence/v06/reports` (`limit`, `offset`)
  - `GET /api/platform/traffic-intelligence/v05/reports` (`limit`, `offset`)
- All 31/31 routes in `traffic_intel_routes.py` remain capability-guarded (`alerts:read` / `cases:write`).
