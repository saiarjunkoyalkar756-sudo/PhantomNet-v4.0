"""Phase I1: Durable PostgreSQL-backed Multi-Worker Task Runner.

Uses PostgreSQL transactions and `SELECT ... FOR UPDATE SKIP LOCKED` so multiple
independent worker processes can safely share a single task queue with zero
shared in-memory state. Redis is strictly optional and never the source of truth.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import socket
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend_api.runtime.engine import AutonomousEngine
from backend_api.runtime.manager import PlatformManager
from backend_api.runtime.worker import WorkerPool
from backend_api.shared.database import AsyncSessionLocal, TaskSessionRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository

logger = logging.getLogger("phantomnet.durable_worker")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    raw = value[:-1] + "+00:00" if value.endswith("Z") else value
    dt = datetime.fromisoformat(raw)
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _is_postgres(session: AsyncSession) -> bool:
    bind = session.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


def _default_worker_id() -> str:
    return f"{socket.gethostname()}-{os.getpid()}-{uuid4().hex[:6]}"


async def claim_next_task(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    worker_id: str,
    lease_ttl_sec: int = 30,
    tenant_id: UUID | None = None,
    event_repo: ExecutionEventRepository | None = None,
) -> tuple[UUID, UUID, str] | None:
    """Atomically claim one eligible `queued` task using FOR UPDATE SKIP LOCKED.

    Returns `(tenant_id, task_id, lease_token)` or `None` if no task is available.
    """
    repo = event_repo or ExecutionEventRepository()
    now = _utc_now()
    expires = now + timedelta(seconds=max(5, int(lease_ttl_sec)))

    async with session_factory() as session:
        stmt = (
            select(TaskSessionRow)
            .where(TaskSessionRow.status == "queued")
            .order_by(TaskSessionRow.created_at.asc())
            .limit(1)
        )
        if tenant_id is not None:
            stmt = stmt.where(TaskSessionRow.tenant_id == tenant_id)
        if _is_postgres(session):
            stmt = stmt.with_for_update(skip_locked=True)

        task = (await session.execute(stmt)).scalar_one_or_none()
        if task is None:
            return None

        cp = dict(task.checkpoint or {})
        existing_lease = cp.get("owner_lease") or {}
        existing_exp = _parse_iso(existing_lease.get("expires_at"))
        if existing_exp is not None and existing_exp > now:
            # Another worker still holds an unexpired lease
            return None

        lease_token = uuid4().hex
        from backend_api.runtime.observability import ensure_trace_id, runtime_metrics

        trace_id = ensure_trace_id(cp.get("trace_id"))
        cp["trace_id"] = trace_id
        cp["owner_lease"] = {
            "worker_id": worker_id,
            "lease_token": lease_token,
            "acquired_at": _iso(now),
            "heartbeat_at": _iso(now),
            "expires_at": _iso(expires),
        }
        task.checkpoint = cp
        task.status = "planning"
        task.updated_at = now
        await session.flush()
        runtime_metrics.inc_lease_event("claimed")

        await repo.append_event(
            session,
            tenant_id=task.tenant_id,
            task_id=task.id,
            session_id=task.agent_session_id,
            actor=worker_id,
            action="task.claimed",
            message=f"Worker '{worker_id}' claimed task with {lease_ttl_sec}s lease.",
            payload={"worker_id": worker_id, "lease_expires_at": _iso(expires), "trace_id": trace_id},
        )
        claimed_tenant, claimed_task = task.tenant_id, task.id
        await session.commit()
        return claimed_tenant, claimed_task, lease_token


async def renew_task_lease(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    tenant_id: UUID,
    task_id: UUID,
    worker_id: str,
    lease_token: str,
    lease_ttl_sec: int = 30,
) -> bool:
    """Renew an active task lease if and only if `(worker_id, lease_token)` still owns it."""
    now = _utc_now()
    expires = now + timedelta(seconds=max(5, int(lease_ttl_sec)))
    async with session_factory() as session:
        stmt = select(TaskSessionRow).where(
            TaskSessionRow.id == task_id,
            TaskSessionRow.tenant_id == tenant_id,
        )
        if _is_postgres(session):
            stmt = stmt.with_for_update()
        task = (await session.execute(stmt)).scalar_one_or_none()
        if task is None:
            return False
        cp = dict(task.checkpoint or {})
        lease = cp.get("owner_lease") or {}
        if lease.get("worker_id") != worker_id or lease.get("lease_token") != lease_token:
            return False
        lease["heartbeat_at"] = _iso(now)
        lease["expires_at"] = _iso(expires)
        cp["owner_lease"] = lease
        task.checkpoint = cp
        task.updated_at = now
        await session.commit()
        return True


async def release_task_lease_if_owned(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    tenant_id: UUID,
    task_id: UUID,
    lease_token: str,
    worker_id: str,
    fallback_status: str | None = None,
    reason: str = "",
    event_repo: ExecutionEventRepository | None = None,
) -> bool:
    """Clear `owner_lease` only if this worker still holds `lease_token`.

    Prevents a stale worker from clobbering status after losing ownership.
    Returns True if ownership matched and release succeeded.
    """
    repo = event_repo or ExecutionEventRepository()
    async with session_factory() as session:
        stmt = select(TaskSessionRow).where(
            TaskSessionRow.id == task_id,
            TaskSessionRow.tenant_id == tenant_id,
        )
        if _is_postgres(session):
            stmt = stmt.with_for_update()
        task = (await session.execute(stmt)).scalar_one_or_none()
        if task is None:
            return False
        cp = dict(task.checkpoint or {})
        lease = cp.get("owner_lease") or {}
        if lease.get("lease_token") != lease_token:
            await repo.append_event(
                session,
                tenant_id=tenant_id,
                task_id=task_id,
                session_id=task.agent_session_id,
                level="warn",
                actor=worker_id,
                action="worker.stale_result_dropped",
                message=f"Worker '{worker_id}' lost task lease; stale update dropped.",
                payload={"worker_id": worker_id},
            )
            await session.commit()
            return False

        cp.pop("owner_lease", None)
        task.checkpoint = cp
        if fallback_status and task.status in {"planning", "running"}:
            task.status = fallback_status
            await repo.append_event(
                session,
                tenant_id=tenant_id,
                task_id=task_id,
                session_id=task.agent_session_id,
                level="warn",
                actor=worker_id,
                action="task.released",
                message=reason or f"Worker '{worker_id}' released task back to '{fallback_status}'.",
                payload={"worker_id": worker_id, "status": fallback_status},
            )
        task.updated_at = _utc_now()
        await session.commit()
        return True


async def recover_expired_task_leases(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    tenant_id: UUID | None = None,
    manager: PlatformManager | None = None,
    event_repo: ExecutionEventRepository | None = None,
) -> dict[str, int]:
    """Recover expired intent leases and expired task owner leases back to `queued`."""
    mgr = manager or PlatformManager()
    repo = event_repo or ExecutionEventRepository()
    now = _utc_now()

    async with session_factory() as session:
        recovered_intents = await mgr.recover_expired_leases(session, tenant_id=tenant_id)
        stmt = select(TaskSessionRow).where(TaskSessionRow.status.in_(["planning", "running"]))
        if tenant_id is not None:
            stmt = stmt.where(TaskSessionRow.tenant_id == tenant_id)
        if _is_postgres(session):
            stmt = stmt.with_for_update(skip_locked=True)

        candidates = (await session.execute(stmt)).scalars().all()
        recovered_tasks = 0
        for task in candidates:
            cp = dict(task.checkpoint or {})
            lease = cp.get("owner_lease") or {}
            exp = _parse_iso(lease.get("expires_at"))
            if exp is not None and exp <= now:
                stale_worker = lease.get("worker_id", "unknown")
                cp.pop("owner_lease", None)
                task.checkpoint = cp
                task.status = "queued"
                task.updated_at = now
                recovered_tasks += 1
                await repo.append_event(
                    session,
                    tenant_id=task.tenant_id,
                    task_id=task.id,
                    session_id=task.agent_session_id,
                    level="warn",
                    actor="recovery",
                    action="task.lease_recovered",
                    message=f"Expired lease held by '{stale_worker}' recovered; task requeued.",
                    payload={"stale_worker_id": stale_worker, "expired_at": _iso(exp)},
                )
        await session.commit()
    return {"recovered_intents": recovered_intents, "recovered_tasks": recovered_tasks}


class DurableWorker:
    """Independent PostgreSQL-backed worker process executing queued agent tasks."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        *,
        worker_id: str | None = None,
        lease_ttl_sec: int = 30,
        heartbeat_interval_sec: float = 10.0,
        poll_interval_sec: float = 0.5,
        shutdown_grace_sec: float = 10.0,
        intent_concurrency: int = 2,
        tenant_id: UUID | None = None,
    ) -> None:
        self._session_factory = session_factory or AsyncSessionLocal
        self.worker_id = worker_id or _default_worker_id()
        self.lease_ttl_sec = max(5, int(lease_ttl_sec))
        self.heartbeat_interval_sec = max(0.2, float(heartbeat_interval_sec))
        self.poll_interval_sec = max(0.05, float(poll_interval_sec))
        self.shutdown_grace_sec = max(0.5, float(shutdown_grace_sec))
        self.intent_concurrency = max(1, int(intent_concurrency))
        self.tenant_id = tenant_id
        self._stop_event = asyncio.Event()
        self._active_task: asyncio.Task[Any] | None = None

    def request_shutdown(self) -> None:
        logger.info("Worker '%s' received shutdown request.", self.worker_id)
        self._stop_event.set()

    async def _heartbeat_loop(self, tenant_id: UUID, task_id: UUID, lease_token: str, lost_event: asyncio.Event) -> None:
        while not self._stop_event.is_set():
            try:
                await asyncio.sleep(self.heartbeat_interval_sec)
            except asyncio.CancelledError:
                return
            try:
                still_owned = await renew_task_lease(
                    self._session_factory,
                    tenant_id=tenant_id,
                    task_id=task_id,
                    worker_id=self.worker_id,
                    lease_token=lease_token,
                    lease_ttl_sec=self.lease_ttl_sec,
                )
            except Exception as exc:
                logger.warning("Worker '%s' heartbeat DB error for %s: %s", self.worker_id, task_id, exc)
                continue
            if not still_owned:
                logger.warning("Worker '%s' lost lease on task %s.", self.worker_id, task_id)
                lost_event.set()
                return

    async def run_once(self) -> bool:
        """Recover expired leases, claim at most one task, and run it to completion."""
        try:
            await recover_expired_task_leases(self._session_factory, tenant_id=self.tenant_id)
            claimed = await claim_next_task(
                self._session_factory,
                worker_id=self.worker_id,
                lease_ttl_sec=self.lease_ttl_sec,
                tenant_id=self.tenant_id,
            )
        except Exception as exc:
            logger.warning("Worker '%s' transient DB error during claim: %s", self.worker_id, exc)
            return False

        if claimed is None:
            return False

        t_id, task_id, lease_token = claimed
        logger.info("Worker '%s' executing task %s", self.worker_id, task_id)
        lost_event = asyncio.Event()
        hb = asyncio.create_task(self._heartbeat_loop(t_id, task_id, lease_token, lost_event))
        pool = WorkerPool(self._session_factory, concurrency=self.intent_concurrency, lease_ttl_sec=self.lease_ttl_sec)
        engine = AutonomousEngine(self._session_factory, worker_pool=pool)

        try:
            await engine.run_task(tenant_id=t_id, task_id=task_id)
            await release_task_lease_if_owned(
                self._session_factory,
                tenant_id=t_id,
                task_id=task_id,
                lease_token=lease_token,
                worker_id=self.worker_id,
            )
        except asyncio.CancelledError:
            await release_task_lease_if_owned(
                self._session_factory,
                tenant_id=t_id,
                task_id=task_id,
                lease_token=lease_token,
                worker_id=self.worker_id,
                fallback_status="queued",
                reason=f"Worker '{self.worker_id}' stopped gracefully; task requeued.",
            )
            raise
        finally:
            hb.cancel()
            await asyncio.gather(hb, return_exceptions=True)
        return True

    async def run_forever(self, *, max_tasks: int | None = None) -> int:
        """Main worker loop. Exits cleanly after shutdown request or `max_tasks`."""
        logger.info("DurableWorker '%s' started (lease_ttl=%ss).", self.worker_id, self.lease_ttl_sec)
        processed = 0
        while not self._stop_event.is_set():
            self._active_task = asyncio.create_task(self.run_once())
            try:
                worked = await self._active_task
            except asyncio.CancelledError:
                break
            finally:
                self._active_task = None

            if worked:
                processed += 1
                if max_tasks is not None and processed >= max_tasks:
                    break
            else:
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=self.poll_interval_sec)
                except asyncio.TimeoutError:
                    pass
        logger.info("DurableWorker '%s' stopped (processed=%d).", self.worker_id, processed)
        return processed


def main() -> None:
    parser = argparse.ArgumentParser(description="PhantomNet Durable PostgreSQL Worker (Phase I1)")
    parser.add_argument("--worker-id", default=None)
    parser.add_argument("--lease-ttl", type=int, default=30)
    parser.add_argument("--heartbeat", type=float, default=10.0)
    parser.add_argument("--poll-interval", type=float, default=0.5)
    parser.add_argument("--max-tasks", type=int, default=None)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    worker = DurableWorker(
        worker_id=args.worker_id,
        lease_ttl_sec=args.lease_ttl,
        heartbeat_interval_sec=args.heartbeat,
        poll_interval_sec=args.poll_interval,
    )

    async def _run() -> None:
        loop = asyncio.get_running_loop()
        for sig_name in ("SIGINT", "SIGTERM"):
            sig = getattr(signal, sig_name, None)
            if sig is not None:
                try:
                    loop.add_signal_handler(sig, worker.request_shutdown)
                except NotImplementedError:
                    pass
        await worker.run_forever(max_tasks=args.max_tasks)

    asyncio.run(_run())


if __name__ == "__main__":
    main()
