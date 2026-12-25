# PhantomNet SLO Catalog (Proposed Pre-GA Targets)

> **Notice:** Targets below are **proposed pre-GA objectives**, not achieved production SLAs. Alerting rules are documented, not yet connected to a live paging system.

| SLI | Source | Proposed SLO | Alert Trigger (Proposed) |
| --- | --- | --- | --- |
| Gateway availability | `GET /ready` | `>= 99.5%` | 2 consecutive failed probes |
| API error rate (5xx) | `/metrics` HTTP counters | `< 1.0%` | `> 2%` over 5m |
| Worker lease expiry rate | `/metrics` `lease_events_total` | `< 5%` of claims | Spike `> 5` expired/15m |
| Shared runtime Redis health | `runtime_metrics.state_mode()` | `redis_shared` in multi-replica | `process_local_fallback` > 5m in prod |
| Backup freshness | Backup catalog manifest | `<= 24h` (alpha) / `<= 6h` (prod) | Age `> 30h` / `> 8h` |
| Simulation enforcement invariant | `enforcement_executed` | `0` violations | Immediate page if `True` |
