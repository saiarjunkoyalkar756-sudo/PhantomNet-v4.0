# Durable Multi-Worker Execution (Phase I1)

> **Status:** Implemented in `backend_api/runtime/durable_worker.py` (zero database migrations).
> **Source of truth:** PostgreSQL 16 (`SELECT ... FOR UPDATE SKIP LOCKED`). Redis, Neo4j, Kafka, and Redpanda are strictly optional and never required for correctness.

## Architecture

- **Task claiming (`claim_next_task`):** Atomically selects one `queued` row in `task_sessions` using `FOR UPDATE SKIP LOCKED` on PostgreSQL, writes `checkpoint.owner_lease` (`worker_id`, `lease_token`, `acquired_at`, `heartbeat_at`, `expires_at`), transitions to `planning`, and records an append-only `task.claimed` event.
- **Heartbeat & renewal (`renew_task_lease` / `WorkerPool.renew_lease`):** Periodically extends `expires_at` only while `(worker_id, lease_token)` still matches the persisted lease.
- **Stale-worker protection (`release_task_lease_if_owned`):** Verifies `lease_token` under row lock before releasing or updating status; mismatched stale workers drop their update and log `worker.stale_result_dropped`.
- **Crash recovery (`recover_expired_task_leases`):** Finds abandoned `planning`/`running` tasks whose `owner_lease.expires_at <= now` (plus expired `worker_leases` rows), removes the dead lease, requeues the task to `queued`, and logs `task.lease_recovered`.
- **Graceful shutdown:** `SIGINT` / `SIGTERM` stops claiming new work; in-flight cancellation releases ownership back to `queued`.

## Running Multiple Independent Workers

```bash
python -m backend_api.runtime.durable_worker --worker-id worker-1 --lease-ttl 30 --heartbeat 10
python -m backend_api.runtime.durable_worker --worker-id worker-2 --lease-ttl 30 --heartbeat 10
```

## Known Limitations

- Single-database coordination via PostgreSQL row locks; horizontal throughput beyond moderate worker counts has not been benchmarked.
- Task-level `owner_lease` is currently stored inside `task_sessions.checkpoint` (JSONB) to avoid adding a schema migration in Phase I1.
- Redis pub/sub wake-up hints are optional future optimization; workers currently poll PostgreSQL (`--poll-interval`, default `0.5s`).
