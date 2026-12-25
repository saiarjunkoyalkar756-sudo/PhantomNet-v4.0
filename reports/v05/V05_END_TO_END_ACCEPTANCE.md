# PhantomNet V0.5 — End-to-End Acceptance

Executed via `tests/test_v05_investigation_engine.py`:
- Multi-domain replay (firewall port scan + SSH brute-force→accept + nginx web probe + Zeek DNS NXDOMAIN).
- `POST /api/platform/traffic-intelligence/v05/investigate` -> `201`, all `9` agents executed, `5` handoffs, `1` reconstructed attack chain, evidence graph populated (`>10` nodes, `>10` edges), `single_event_web_probe` false-positive note surfaced, explainable risk `critical`.
- Restart recovery verified via file-backed SQLite engine disposal + `GET /v05/reports/{report_id}` (`200`).
- Tenant isolation verified (`404` and `total=0` for second tenant).
- All 4 live adapters/transports spied (`0` calls); `enforcement_enabled=false`, `enforcement_executed=false`, `is_simulated=true`, `can_self_approve=false`.
