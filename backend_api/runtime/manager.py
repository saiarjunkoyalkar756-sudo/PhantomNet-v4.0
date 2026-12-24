"""PlatformManager — controls persistent task lifecycle, checkpoints, and lease recovery."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.runtime.lifecycle import validate_transition
from backend_api.shared.database import (
    AgentIntentRow,
    TaskCheckpointRow,
    TaskSessionRow,
    WorkerLeaseRow,
)
from backend_api.shared.execution_event_repository import ExecutionEventRepository


class PlatformManager:
    """Tenant-scoped lifecycle & recovery manager for persistent autonomous tasks."""

    def __init__(self, event_repo: ExecutionEventRepository | None = None) -> None:
        self._events = event_repo or ExecutionEventRepository()

    async def get_task(self, session: AsyncSession, *, tenant_id: UUID, task_id: UUID) -> TaskSessionRow:
        row = (
            await session.execute(
                select(TaskSessionRow).where(
                    TaskSessionRow.id == task_id,
                    TaskSessionRow.tenant_id == tenant_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise LookupError("Task not found for tenant.")
        return row

    async def save_checkpoint(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        task: TaskSessionRow,
        state_snapshot: dict[str, Any],
    ) -> TaskCheckpointRow:
        last_seq = (
            await session.execute(
                select(func.coalesce(func.max(TaskCheckpointRow.sequence_no), 0)).where(
                    TaskCheckpointRow.task_id == task.id,
                    TaskCheckpointRow.tenant_id == tenant_id,
                )
            )
        ).scalar_one()
        checkpoint = TaskCheckpointRow(
            tenant_id=tenant_id,
            task_id=task.id,
            sequence_no=int(last_seq) + 1,
            task_status=task.status,
            state_snapshot=dict(state_snapshot),
        )
        session.add(checkpoint)
        existing_cp = task.checkpoint or {}
        next_checkpoint = {
            "sequence_no": checkpoint.sequence_no,
            "status": task.status,
            **state_snapshot,
        }
        for preserved_key in ("agent_snapshot", "dag", "owner_lease", "trace_id", "budget_status"):
            if existing_cp.get(preserved_key) is not None and preserved_key not in next_checkpoint:
                next_checkpoint[preserved_key] = existing_cp[preserved_key]
        task.checkpoint = next_checkpoint
        await session.flush()
        return checkpoint

    async def transition_task(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        task_id: UUID,
        next_status: str,
        actor: str = "manager",
        reason: str = "",
        snapshot: dict[str, Any] | None = None,
    ) -> TaskSessionRow:
        task = await self.get_task(session, tenant_id=tenant_id, task_id=task_id)
        prev = task.status
        validated = validate_transition(prev, next_status)
        task.status = validated
        await session.flush()

        await self.save_checkpoint(
            session,
            tenant_id=tenant_id,
            task=task,
            state_snapshot={"from_status": prev, "to_status": validated, "reason": reason, **(snapshot or {})},
        )
        await self._events.append_event(
            session,
            tenant_id=tenant_id,
            task_id=task.id,
            session_id=task.agent_session_id,
            actor=actor,
            action=f"task.{validated}",
            message=reason or f"Task transitioned from '{prev}' to '{validated}'.",
            payload={"from_status": prev, "to_status": validated},
        )
        return task

    async def recover_expired_leases(self, session: AsyncSession, *, tenant_id: UUID | None = None) -> int:
        """Release expired worker leases and return their intents to 'pending' for retry."""
        now = datetime.now(timezone.utc)
        stmt = select(WorkerLeaseRow).where(WorkerLeaseRow.expires_at <= now)
        if tenant_id is not None:
            stmt = stmt.where(WorkerLeaseRow.tenant_id == tenant_id)
        expired = (await session.execute(stmt)).scalars().all()
        recovered = 0
        for lease in expired:
            intent = (
                await session.execute(
                    select(AgentIntentRow).where(
                        AgentIntentRow.id == lease.intent_id,
                        AgentIntentRow.tenant_id == lease.tenant_id,
                    )
                )
            ).scalar_one_or_none()
            if intent is not None and intent.status == "claimed":
                if intent.attempts >= intent.max_attempts:
                    intent.status = "failed"
                    intent.last_error = "Worker lease expired after max attempts."
                else:
                    intent.status = "pending"
                    intent.last_error = "Worker lease expired; requeued for recovery."
                recovered += 1
            await session.execute(delete(WorkerLeaseRow).where(WorkerLeaseRow.id == lease.id))
        await session.flush()
        return recovered
