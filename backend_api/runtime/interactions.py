"""Human-in-the-loop clarification & approval interaction service."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.runtime.manager import PlatformManager
from backend_api.shared.database import HumanInteractionRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository


class InteractionConflictError(RuntimeError):
    """Raised when answering an already-resolved interaction."""


class HumanInteractionService:
    """Persists clarification/approval requests and pauses/resumes tasks safely."""

    def __init__(
        self,
        manager: PlatformManager | None = None,
        event_repo: ExecutionEventRepository | None = None,
    ) -> None:
        self._manager = manager or PlatformManager()
        self._events = event_repo or ExecutionEventRepository()

    async def request_input(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        task_id: UUID,
        question: str,
        interaction_type: str = "clarification",
        options: list[str] | None = None,
        actor: str = "agent",
    ) -> HumanInteractionRow:
        task = await self._manager.get_task(session, tenant_id=tenant_id, task_id=task_id)
        row = HumanInteractionRow(
            tenant_id=tenant_id,
            task_id=task_id,
            interaction_type=interaction_type,
            question=question.strip(),
            options_json=list(options or []),
            status="pending",
        )
        session.add(row)
        await session.flush()

        if task.status in {"queued", "planning", "running"}:
            await self._manager.transition_task(
                session,
                tenant_id=tenant_id,
                task_id=task_id,
                next_status="waiting_for_input",
                actor=actor,
                reason=f"Waiting for human {interaction_type}.",
                snapshot={"interaction_id": str(row.id)},
            )
        await self._events.append_event(
            session,
            tenant_id=tenant_id,
            task_id=task_id,
            actor=actor,
            action="human.input_required",
            message=row.question,
            payload={"interaction_id": str(row.id), "interaction_type": interaction_type},
        )
        return row

    async def respond(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        interaction_id: UUID,
        response_text: str,
        responded_by: str,
    ) -> HumanInteractionRow:
        row = (
            await session.execute(
                select(HumanInteractionRow).where(
                    HumanInteractionRow.id == interaction_id,
                    HumanInteractionRow.tenant_id == tenant_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise LookupError("Interaction not found for tenant.")
        if row.status != "pending":
            raise InteractionConflictError(f"Interaction is already '{row.status}'.")

        row.response_text = response_text.strip()
        row.responded_by = responded_by
        row.responded_at = datetime.now(timezone.utc)
        row.status = "answered"
        await session.flush()

        task = await self._manager.get_task(session, tenant_id=tenant_id, task_id=row.task_id)
        if task.status == "waiting_for_input":
            await self._manager.transition_task(
                session,
                tenant_id=tenant_id,
                task_id=row.task_id,
                next_status="queued",
                actor=responded_by,
                reason="Human input received; requeued to resume from checkpoint.",
                snapshot={"interaction_id": str(row.id), "response_text": row.response_text},
            )
        await self._events.append_event(
            session,
            tenant_id=tenant_id,
            task_id=row.task_id,
            actor=responded_by,
            action="human.input_received",
            message=f"Received response for interaction '{row.id}'.",
            payload={"interaction_id": str(row.id)},
        )
        return row
