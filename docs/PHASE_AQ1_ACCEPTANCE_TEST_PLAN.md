# PhantomNet Phase AQ-1 — Distributed Rate-Limiting Acceptance Test Plan

**Status:** Specification only — tests to be implemented in the follow-up implementation milestone.

| Test ID | Scenario | Expected Result |
| --- | --- | --- |
| AQ1-01 | Two independent OS processes share disposable Redis 7; quota = `10/min` | Process A sends 6, Process B sends 6 → total 10 allowed, 2 return `429` |
| AQ1-02 | Process A restarts mid-window | Shared counter in Redis persists; quota is NOT reset |
| AQ1-03 | `REDIS_URL` unset in `development` / `testing` | Starts in `process_local_fallback` with explicit warning |
| AQ1-04 | `REDIS_URL` unset in `production` with fail-closed policy | Startup fails cleanly with secret-free error message |
| AQ1-05 | Redis outage mid-traffic | Behaviour matches configured `fail_mode`; never silently reports `redis_shared` |
| AQ1-06 | Redis recovery after outage | Shared mode resumes without corrupting keys or leaking credentials |
| AQ1-07 | Tenant A exhausts authenticated quota | Tenant B remains unaffected (zero cross-tenant key collision) |
| AQ1-08 | Gateway shutdown | Redis client closes cleanly with no dangling connections |
| AQ1-09 | Existing regression suite | All auth, RBAC, health, and platform API tests continue passing |

**Constraint:** All tests must run strictly against disposable local Redis (`127.0.0.1`) and synthetic requests — never external targets or production credentials.
