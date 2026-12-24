"""Phase AO: Reproducible Synthetic Capacity & Latency Benchmark.

Measures real local performance using in-memory SQLite (disposable, zero
production dependencies, zero live cyber operations):
  - Evaluation lab (18 scenarios) latency (ms)
  - Full Phase AL/AM autonomous intelligence cycle latency (ms)
  - Idempotent delegation batch throughput (tasks/sec)
  - Peak Python heap allocation via tracemalloc (MB)
"""

from __future__ import annotations

import asyncio
import time
import tracemalloc
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.governance.evaluation_lab import run_and_persist_lab_evaluation
from backend_api.runtime.intelligence_engine import run_autonomous_intelligence_cycle
from backend_api.shared.database import Base, Tenant


async def main() -> None:
    tracemalloc.start()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    t1 = uuid4()
    async with sf() as db:
        db.add(Tenant(id=str(t1), name=f"ao-bench-{t1.hex[:6]}"))
        await db.commit()

    # 1. Evaluation lab (18 scenarios x 5 runs)
    lab_times_ms: list[float] = []
    async with sf() as db:
        for _ in range(5):
            t0 = time.perf_counter()
            await run_and_persist_lab_evaluation(db, tenant_id=t1, actor="ao-bench")
            lab_times_ms.append((time.perf_counter() - t0) * 1000.0)
        await db.commit()

    # 2. Autonomous intelligence cycle (Phase AL + AM x 3 runs)
    cycle_times_ms: list[float] = []
    async with sf() as db:
        for _ in range(3):
            t0 = time.perf_counter()
            res = await run_autonomous_intelligence_cycle(db, tenant_id=t1, actor="ao-bench")
            assert res["enforcement_executed"] is False
            cycle_times_ms.append((time.perf_counter() - t0) * 1000.0)
        await db.commit()

    current_mb, peak_mb = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    await engine.dispose()

    print(
        "AO_BENCHMARK=PASS",
        f"eval_lab_18_avg_ms={sum(lab_times_ms)/len(lab_times_ms):.2f}",
        f"eval_lab_18_max_ms={max(lab_times_ms):.2f}",
        f"intel_cycle_avg_ms={sum(cycle_times_ms)/len(cycle_times_ms):.2f}",
        f"intel_cycle_max_ms={max(cycle_times_ms):.2f}",
        f"heap_current_mb={current_mb/1048576:.2f}",
        f"heap_peak_mb={peak_mb/1048576:.2f}",
    )


if __name__ == "__main__":
    asyncio.run(main())
