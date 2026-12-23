"""Durable PostgreSQL-backed background execution manager.

Never relies on untracked fire-and-forget tasks: every active run is tracked by
task_id, guarded against duplicate concurrent runs, recovers expired leases on
startup, and shuts down gracefully.
"""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend_api.runtime.engine import AutonomousEngine
from backend_api.runtime.manager import PlatformManager
from backend_api.runtime.worker import WorkerPool
from backend_api.shared.database import AsyncSessionLocal, TaskSessionRow


class BackgroundExecutionManager:
    """Manages tracked background autonomous task executions backed by PostgreSQL."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        *,
        manager: PlatformManager | None = None,
        max_concurrent_tasks: int = 4,
    ) -> None:
        self._session_factory = session_factory or AsyncSessionLocal
        self._manager = manager or PlatformManager()
        self._semaphore = asyncio.Semaphore(max(1, int(max_concurrent_tasks)))
        self._active_tasks: dict[UUID, asyncio.Task[Any]] = {}
        self._lock = asyncio.Lock()
        self._shutting_down = False

    def is_running(self, task_id: UUID) -> bool:
        bg = self._active_tasks.get(task_id)
        return bg is not None and not bg.done()

    async def start_background(
        self,
        *,
        tenant_id: UUID,
        task_id: UUID,
        concurrency: int = 2,
    ) -> tuple[TaskSessionRow, bool]:
        """Enqueue a task and launch a tracked background runner.

        Returns `(task_row, started_new)`. If the task is already running, returns
        `(task_row, False)` without spawning a duplicate runner.
        """
        async with self._lock:
            async with self._session_factory() as session:
                task = await self._manager.get_task(session, tenant_id=tenant_id, task_id=task_id)
                if self.is_running(task_id):
                    return task, False
                if task.status in {"pending", "created", "failed", "cancelled", "paused", "waiting_for_input"}:
                    task = await self._manager.transition_task(
                        session,
                        tenant_id=tenant_id,
                        task_id=task_id,
                        next_status="queued",
                        reason="Task enqueued for background execution.",
                    )
                    await session.commit()

            if self._shutting_down:
                async with self._session_factory() as session:
                    return await self._manager.get_task(session, tenant_id=tenant_id, task_id=task_id), False

            async def _runner() -> None:
                async with self._semaphore:
                    pool = WorkerPool(self._session_factory, concurrency=concurrency)
                    engine = AutonomousEngine(self._session_factory, manager=self._manager, worker_pool=pool)
                    try:
                        await engine.run_task(tenant_id=tenant_id, task_id=task_id)
                    except asyncio.CancelledError:
                        async with self._session_factory() as s:
                            t = await self._manager.get_task(s, tenant_id=tenant_id, task_id=task_id)
                            if t.status in {"queued", "planning", "running"}:
                                await self._manager.transition_task(
                                    s, tenant_id=tenant_id, task_id=task_id, next_status="paused", reason="Paused on graceful shutdown."
                                )
                                await s.commit()
                        raise
                    finally:
                        self._active_tasks.pop(task_id, None)

            bg_task = asyncio.create_task(_runner(), name=f"phantomnet-task-{task_id}")
            self._active_tasks[task_id] = bg_task

            async with self._session_factory() as session:
                task = await self._manager.get_task(session, tenant_id=tenant_id, task_id=task_id)
                return task, True

    async def recover_on_startup(self, *, tenant_id: UUID | None = None) -> dict[str, int]:
        """Recover expired leases and requeue orphaned in-flight tasks after restart."""
        async with self._session_factory() as session:
            recovered_leases = await self._manager.recover_expired_leases(session, tenant_id=tenant_id)
            stmt = select(TaskSessionRow).where(TaskSessionRow.status.in_(["queued", "planning", "running"]))
            if tenant_id is not None:
                stmt = stmt.where(TaskSessionRow.tenant_id == tenant_id)
            orphans = (await session.execute(stmt)).scalars().all()
            requeued = 0
            for task in orphans:
                if not self.is_running(task.id):
                    if task.status in {"planning", "running"}:
                        task.status = "queued"
                    requeued += 1
            await session.commit()
        return {"recovered_leases": recovered_leases, "orphaned_tasks": requeued}

    async def wait_for_task(self, task_id: UUID, timeout: float = 15.0) -> bool:
        bg = self._active_tasks.get(task_id)
        if bg is None:
            return True
        await asyncio.wait_for(asyncio.shield(bg), timeout=timeout)
        return True

    async def shutdown(self, timeout: float = 5.0) -> int:
        """Gracefully stop launching new work and wait/cancel tracked background tasks."""
        self._shutting_down = True
        pending = [t for t in self._active_tasks.values() if not t.done()]
        if not pending:
            return 0
        done, still_running = await asyncio.wait(pending, timeout=timeout)
        for task in still_running:
            task.cancel()
        if still_running:
            await asyncio.gather(*still_running, return_exceptions=True)
        self._active_tasks.clear()
        return len(done) + len(still_running)
