#!/usr/bin/env bash
# Phase AQ-1: Real Two-Process Disposable Redis 7 Distributed Rate-Limit Verification
set -euo pipefail

CN="phantomnet-aq1-redis"
docker rm -f "$CN" >/dev/null 2>&1 || true
trap 'docker rm -f "$CN" >/dev/null 2>&1 || true' EXIT

docker run -d --rm --name "$CN" -p 127.0.0.1:56380:6379 redis:7-alpine >/dev/null
sleep 2

docker run --rm --network host \
  python:3.12-slim bash -lc '
    set -euo pipefail
    pip install --quiet limits redis >/dev/null
    python - <<PY
import multiprocessing
from limits import parse
from limits.storage import storage_from_string
from limits.strategies import FixedWindowRateLimiter

URI = "redis://127.0.0.1:56380/0"
ITEM = parse("10/minute")
KEY = "phantomnet:v1:rl:tenant:t1:user:u1"

def hit_batch(q, n):
    storage = storage_from_string(URI)
    limiter = FixedWindowRateLimiter(storage)
    ok = sum(1 for _ in range(n) if limiter.hit(ITEM, KEY))
    q.put(ok)

q = multiprocessing.Queue()
p1 = multiprocessing.Process(target=hit_batch, args=(q, 6))
p2 = multiprocessing.Process(target=hit_batch, args=(q, 6))
p1.start(); p2.start()
p1.join(timeout=15); p2.join(timeout=15)
assert p1.exitcode == 0 and p2.exitcode == 0
allowed = q.get() + q.get()
rejected = 12 - allowed
assert allowed == 10 and rejected == 2, f"allowed={allowed} rejected={rejected}"

# Simulated process restart: fresh storage/limiter instance must still reject
s_restart = storage_from_string(URI)
l_restart = FixedWindowRateLimiter(s_restart)
assert l_restart.hit(ITEM, KEY) is False, "Quota must persist across restart"

print(f"AQ1_TWO_PROCESS_REDIS_RL=PASS allowed={allowed} rejected={rejected} restart_persisted=True")
PY
  '
