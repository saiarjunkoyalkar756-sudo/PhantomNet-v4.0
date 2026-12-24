# PhantomNet Feature Matrix

| Capability | Status | Enforcement / Mode | Notes |
| --- | --- | --- | --- |
| Auth, RBAC, Tenant Isolation, First-Admin Bootstrap | Implemented & Tested | Live platform | Tested in `test_release_blockers.py` & PG16 CI |
| Durable Multi-Worker Claiming & Leases | Implemented & Tested | Live platform | `SELECT ... FOR UPDATE SKIP LOCKED` + `--profile worker` |
| Provider Failover & Circuit Breaker | Implemented & Tested | Live platform | Wired to planner & Studio chat/test |
| DAG Workflow Validator & Executor | Implemented & Tested | Simulation-safe handlers | React Flow UI + `/workflows/{validate,execute}` |
| Observability (`/metrics`, `/ready`, Trace IDs, Budgets) | Implemented & Tested | Live platform | Bounded labels, unified `/metrics` |
| Multi-Agent Role Registry & Delegation (Phase W) | Implemented & Tested | Simulation-only | 11 roles, `/multi-agent` UI |
| Investigation Workspace (Phase X) | Implemented & Tested | Simulation-only | Facts vs hypotheses, `/investigations` UI |
| Structured Knowledge & Memory (Phase Y) | Implemented & Tested | Simulation-only | 9 types, supersession, conflicts, role-scoped |
| Synthetic Evaluation Dashboard (Phase Z) | Implemented & Tested | Simulation-only | `/evaluations` UI + JSON export |
| Governance & Integration Contracts (Phase V/AA) | Implemented & Tested | `enforcement_enabled=false` | No live cyber connectors enabled |
| Resilience & Recovery Planning (Phase AB) | Implemented & Tested | Simulation-only | `/recovery` UI, self-approval blocked, verification evidence required |
| Autonomous Delegation Dispatch (Phase AC) | Implemented & Tested | `at_least_once_idempotent` | `/workers` UI, batch enqueue, parent aggregation, lease overview |
| Optional Redis Shared Runtime State (Phase AH/AJ) | Implemented & Verified | Redis shared / local fallback | Wired into `RuntimeMetrics` & `ProviderFailoverPool`; 2-process Redis 7 verified |
| Full-Schema PG16 Backup & Restore Drill (Phase AJ) | Implemented & Verified | Local disposable | `scripts/backup_restore_verify.sh` (68 tables, Alembic `a7b8c9d0e1f2`) |
| Neural Vector / Embedding Semantic Search | Not Implemented | Planned optional adapter | Baseline is honest hybrid keyword/tag/recency/confidence |
| Live Cyber Monitoring / Blocking / Firewall Ops | Out of Scope | Disabled | Strictly synthetic & simulation-only |
