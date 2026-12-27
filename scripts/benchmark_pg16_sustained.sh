#!/usr/bin/env bash
# Phase AQ-4: Disposable PostgreSQL 16 Sustained Concurrent Workload Benchmark
# Never touches existing development or production databases/volumes.
set -euo pipefail

CN="phantomnet-aq4-pg"
REPO="/mnt/c/Users/koyal/Downloads/phantomnet/PhantomNet-v4.0"
docker rm -f "$CN" >/dev/null 2>&1 || true
trap 'docker rm -f "$CN" >/dev/null 2>&1 || true' EXIT

docker run -d --rm --name "$CN" \
  -e POSTGRES_DB=phantomnet_aq4 \
  -e POSTGRES_USER=pn_aq4 \
  -e POSTGRES_PASSWORD=aq4-ephemeral-pass \
  -p 127.0.0.1:55434:5432 \
  postgres:16-alpine >/dev/null

for i in $(seq 1 30); do
  if docker exec "$CN" pg_isready -U pn_aq4 -d phantomnet_aq4 >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

docker run --rm --network host \
  -v "$REPO:/app" \
  -w /app \
  -e PYTHONPATH=. \
  -e ENVIRONMENT=testing \
  -e DATABASE_URL=postgresql+asyncpg://pn_aq4:aq4-ephemeral-pass@127.0.0.1:55434/phantomnet_aq4 \
  -e DB_PASSWORD=aq4-ephemeral-pass \
  -e REDIS_URL=redis://127.0.0.1:6379/0 \
  -e JWT_SECRET_KEY=ci-ephemeral-jwt-secret-key-at-least-32-chars \
  python:3.12-slim bash -lc '
    set -euo pipefail
    pip install --quiet alembic "sqlalchemy[asyncio]" greenlet asyncpg "psycopg[binary]" pydantic pydantic-settings python-dotenv loguru cryptography httpx redis slowapi >/dev/null
    python -m alembic -c backend_api/alembic.ini upgrade head >/dev/null 2>&1
    echo "ALEMBIC_READY=OK"

    python -u - <<PY
import asyncio, os, statistics, time, tracemalloc
from uuid import uuid4
from sqlalchemy import text, select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from backend_api.shared.database import Tenant, TaskSessionRow
from backend_api.governance.evaluation_lab import run_and_persist_lab_evaluation, list_lab_runs
from backend_api.runtime.intelligence_engine import run_autonomous_intelligence_cycle

def pct(vals, p):
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[idx], 2)

async def main():
    url = os.environ["DATABASE_URL"]
    eng = create_async_engine(url, pool_size=10, max_overflow=10, pool_pre_ping=True)
    sf = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    t1, t2 = uuid4(), uuid4()
    async with sf() as db:
        from datetime import datetime
        now_naive = datetime.utcnow()
        db.add(Tenant(id=str(t1), name=f"aq4-t1-{t1.hex[:6]}", created_at=now_naive))
        db.add(Tenant(id=str(t2), name=f"aq4-t2-{t2.hex[:6]}", created_at=now_naive))
        await db.commit()

    tracemalloc.start()
    t_start = time.perf_counter()
    errors = 0

    # 1. Warmup + concurrent task create/complete (40 tasks across 2 tenants, concurrency=8)
    task_lat = []
    sem = asyncio.Semaphore(8)
    async def do_task(idx):
        nonlocal errors
        tid = t1 if idx % 2 == 0 else t2
        async with sem:
            t0 = time.perf_counter()
            try:
                async with sf() as db:
                    row = TaskSessionRow(id=uuid4(), tenant_id=tid, title=f"AQ4 synthetic {idx}", status="pending", agent_key="planner", checkpoint={"idx": idx})
                    db.add(row)
                    await db.flush()
                    row.status = "completed"
                    await db.commit()
                task_lat.append((time.perf_counter() - t0) * 1000.0)
            except Exception:
                errors += 1

    await asyncio.gather(*(do_task(i) for i in range(40)))

    # 2. Evaluation lab runs on PG16 (10 sequential runs)
    eval_lat = []
    for _ in range(10):
        t0 = time.perf_counter()
        try:
            async with sf() as db:
                await run_and_persist_lab_evaluation(db, tenant_id=t1, actor="aq4-bench")
                await db.commit()
            eval_lat.append((time.perf_counter() - t0) * 1000.0)
        except Exception:
            errors += 1

    # 3. Full Phase AL/AM intelligence cycles on PG16 (5 runs)
    cycle_lat = []
    for _ in range(5):
        t0 = time.perf_counter()
        try:
            async with sf() as db:
                res = await run_autonomous_intelligence_cycle(db, tenant_id=t1, actor="aq4-bench")
                assert res["enforcement_executed"] is False
                await db.commit()
            cycle_lat.append((time.perf_counter() - t0) * 1000.0)
        except Exception:
            errors += 1

    # 4. Read-heavy queries + tenant isolation check
    read_lat = []
    for _ in range(20):
        t0 = time.perf_counter()
        try:
            async with sf() as db:
                t1_runs = await list_lab_runs(db, tenant_id=t1, limit=25)
                t2_runs = await list_lab_runs(db, tenant_id=t2, limit=25)
                assert len(t1_runs) == 10 and len(t2_runs) == 0
                active_conns = (await db.execute(text("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database();"))).scalar_one()
            read_lat.append((time.perf_counter() - t0) * 1000.0)
        except Exception:
            errors += 1

    total_sec = time.perf_counter() - t_start
    cur_mb, peak_mb = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    total_ops = len(task_lat) + len(eval_lat) + len(cycle_lat) + len(read_lat)
    await eng.dispose()

    print(f"AQ4_PG16_LOAD=PASS errors={errors} total_ops={total_ops} duration_sec={total_sec:.2f} throughput_ops_s={total_ops/total_sec:.2f} active_conns={active_conns}")
    print(f"TASKS_MS count={len(task_lat)} p50={pct(task_lat,50)} p95={pct(task_lat,95)} p99={pct(task_lat,99)}")
    print(f"EVAL_LAB_MS count={len(eval_lat)} p50={pct(eval_lat,50)} p95={pct(eval_lat,95)} p99={pct(eval_lat,99)}")
    print(f"INTEL_CYCLE_MS count={len(cycle_lat)} p50={pct(cycle_lat,50)} p95={pct(cycle_lat,95)} p99={pct(cycle_lat,99)}")
    print(f"READ_ISOLATION_MS count={len(read_lat)} p50={pct(read_lat,50)} p95={pct(read_lat,95)} p99={pct(read_lat,99)}")
    print(f"HEAP_MB current={cur_mb/1048576:.2f} peak={peak_mb/1048576:.2f}")
    assert errors == 0

asyncio.run(main())
PY
  '
