#!/usr/bin/env bash
# Phase AJ: Real Two-Process Disposable Redis 7 Integration Test
set -euo pipefail

CN="phantomnet-aj-redis"
REPO="/mnt/c/Users/koyal/Downloads/phantomnet/PhantomNet-v4.0"
docker rm -f "$CN" >/dev/null 2>&1 || true
trap 'docker rm -f "$CN" >/dev/null 2>&1 || true' EXIT

docker run -d --rm --name "$CN" -p 127.0.0.1:56379:6379 redis:7-alpine >/dev/null
sleep 2

docker run --rm --network host \
  -v "$REPO:/app" \
  -w /app \
  -e PYTHONPATH=. \
  python:3.12-slim bash -lc '
    set -euo pipefail
    pip install --quiet redis "sqlalchemy[asyncio]" greenlet asyncpg "psycopg[binary]" cryptography loguru pydantic pydantic-settings python-dotenv httpx >/dev/null
    python - <<PY
import multiprocessing, time, redis
from backend_api.runtime.shared_state import SharedRuntimeState
from backend_api.runtime.observability import RuntimeMetrics
from backend_api.gateway_service.provider_pool import ProviderFailoverPool, ProviderProfile

def worker(worker_id, n):
    r = redis.Redis(host="127.0.0.1", port=56379, socket_connect_timeout=2, socket_timeout=2)
    ss = SharedRuntimeState(redis_client=r, metrics_ttl_sec=120, circuit_ttl_sec=60)
    m = RuntimeMetrics(shared_state=ss)
    for _ in range(n):
        m.inc_task("completed")
    if worker_id == 0:
        pool = ProviderFailoverPool([ProviderProfile(name="openai-primary", provider="openai", model="gpt-4o-mini", api_key="dummy")], failure_threshold=1, cooldown_sec=30, shared_state=ss)
        pool._record_failure("openai-primary", "rate_limited", "429")

p1 = multiprocessing.Process(target=worker, args=(0, 25))
p2 = multiprocessing.Process(target=worker, args=(1, 25))
p1.start(); p2.start()
p1.join(timeout=15); p2.join(timeout=15)
assert p1.exitcode == 0 and p2.exitcode == 0, f"codes={p1.exitcode},{p2.exitcode}"

# Observer process reads shared counters and circuit breaker written by workers
r = redis.Redis(host="127.0.0.1", port=56379, socket_connect_timeout=2, socket_timeout=2)
ss = SharedRuntimeState(redis_client=r, metrics_ttl_sec=120, circuit_ttl_sec=60)
m = RuntimeMetrics(shared_state=ss)
snap = m.snapshot()
assert snap["state_mode"] == "redis_shared", snap
assert snap["tasks_total"].get("completed") == 50, snap

pool_obs = ProviderFailoverPool([ProviderProfile(name="openai-primary", provider="openai", model="gpt-4o-mini", api_key="dummy")], failure_threshold=1, cooldown_sec=30, shared_state=ss)
allowed, reason = pool_obs._allow_request("openai-primary")
assert not allowed and "circuit_open" in (reason or ""), (allowed, reason)
assert pool_obs.state_mode() == "redis_shared"
print("TWO_PROCESS_REDIS_SHARED=PASS", "tasks_completed=", snap["tasks_total"]["completed"], "breaker_reason=", reason)

# Verify graceful degradation against unreachable Redis port
bad_r = redis.Redis(host="127.0.0.1", port=59999, socket_connect_timeout=1, socket_timeout=1)
bad_ss = SharedRuntimeState(redis_client=bad_r)
bad_m = RuntimeMetrics(shared_state=bad_ss)
bad_m.inc_task("failed")
bad_snap = bad_m.snapshot()
assert bad_snap["state_mode"] == "process_local_fallback", bad_snap
assert bad_snap["tasks_total"]["failed"] == 1, bad_snap
print("REDIS_OUTAGE_FALLBACK=PASS", "mode=", bad_snap["state_mode"])
PY
  '
