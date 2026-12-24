"""Append-only repository for generic platform execution_events.

Deliberately exposes no update or delete operations. Combined with SQLAlchemy
`before_update` and `before_delete` guards on `ExecutionEventRow`, events are
strictly immutable through the application layer.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.shared.database import ExecutionEventRow


class ExecutionEventRepository:
    """Append-only tenant-scoped execution event store."""

    async def append_event(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID | str,
        actor: str,
        action: str,
        message: str = "",
        level: str = "info",
        session_id: UUID | str | None = None,
        task_id: UUID | str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> ExecutionEventRow:
        from backend_api.runtime.observability import get_trace_id, scrub_trace_payload

        enriched_payload = scrub_trace_payload(dict(payload or {}))
        active_trace = get_trace_id()
        if active_trace and "trace_id" not in enriched_payload:
            enriched_payload["trace_id"] = active_trace

        row = ExecutionEventRow(
            tenant_id=UUID(str(tenant_id)),
            session_id=UUID(str(session_id)) if session_id is not None else None,
            task_id=UUID(str(task_id)) if task_id is not None else None,
            level=level,
            actor=actor,
            action=action,
            message=message,
            payload=enriched_payload,
        )
        session.add(row)
        await session.flush()
        return row

    async def list_events(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID | str,
        task_id: UUID | str | None = None,
        session_id: UUID | str | None = None,
        limit: int = 100,
    ) -> list[ExecutionEventRow]:
        bounded_limit = max(1, min(int(limit), 500))
        stmt = select(ExecutionEventRow).where(ExecutionEventRow.tenant_id == UUID(str(tenant_id)))
        if task_id is not None:
            stmt = stmt.where(ExecutionEventRow.task_id == UUID(str(task_id)))
        if session_id is not None:
            stmt = stmt.where(ExecutionEventRow.session_id == UUID(str(session_id)))
        stmt = stmt.order_by(ExecutionEventRow.created_at.desc()).limit(bounded_limit)
        return list((await session.execute(stmt)).scalars().all())
