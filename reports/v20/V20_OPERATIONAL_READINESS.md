# PhantomNet V2.0 — Operational Readiness

| Area | Current Status | Remaining Gap for Production |
|---|---|---|
| Auth / RBAC | `31/31` routes in `traffic_intel_routes.py` guarded (`alerts:read` / `cases:write`) | Full external IdP / SSO & secret rotation audit |
| Tenant isolation | Verified across V0.5–V1.5 (`404` / `0` leaks) | Automated multi-tenant load testing on Postgres |
| Audit integrity | HMAC-SHA256 + pinned checkpoint tail-truncation detection | External KMS / Vault & immutable off-host log sink |
| Persistence | Restart persistence verified on SQLite | Off-host Postgres backup/restore drill & HA validation |
| Observability | `ExecutionEventRepository` + runtime metrics | Production alerting, sensor-lag & dropped-event SLOs |
| Test portability | Windows suite green (`32` pytest, `69` Vitest, ESLint `0/0`) | Linux CI run for `fcntl`, `docker.errors`, `.sh` preflight, `os.geteuid` |
| Deployment | Local commits through `ff1bf58` | Owner-approved push, EC2 deployment, and browser verification |
