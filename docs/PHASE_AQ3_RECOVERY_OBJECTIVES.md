# PhantomNet Phase AQ-3 — Proposed Recovery Objectives

> **Notice:** All values below are **proposed design targets**, NOT achieved or measured production results.

| Metric | Proposed Target (Single-Node Alpha) | Proposed Target (Pre-GA Production) | Assumption |
| --- | --- | --- | --- |
| RPO (Recovery Point Objective) | `24h` | `<= 1h` (WAL archiving) or `<= 6h` (`pg_dump`) | Scheduled backup job enabled |
| RTO (Recovery Time Objective) | `<= 2h` | `<= 30m` | Clean PG16 host + verified dump available |
| Backup frequency | Daily | Every 6h (+ WAL for 1h RPO) | Off-host object store healthy |
| Retention policy | 7 daily | 14 daily / 8 weekly / 12 monthly | Immutable lock where compliance requires |
| Restore validation drill | Manual pre-release | Weekly automated disposable restore | Separate non-prod DB |
| Max acceptable backup age alert | `30h` | `8h` | Alert fires on missed/failed backup |
