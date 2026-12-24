"""Concurrent Worker Pool with DB-backed leases, timeouts, retries, and backoff."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable
from uuid import UUID, uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend_api.shared.database import AgentIntentRow, WorkerLeaseRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository


IntentHandler = Callable[[AgentIntentRow, dict[str, dict[str, Any]]], Awaitable[dict[str, Any]]]


async def default_productivity_handler(
    intent: AgentIntentRow,
    prior_outputs: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Safe, deterministic productivity handler for built-in intent types."""
    doc_text = str(intent.input_payload.get("document") or intent.objective or intent.title)
    if intent.intent_type == "read_document":
        lines = [line.strip() for line in doc_text.splitlines() if line.strip()]
        return {"kind": "document", "line_count": len(lines), "char_count": len(doc_text), "excerpt": doc_text[:400]}
    if intent.intent_type == "extract_requirements":
        src = prior_outputs.get("read-source-doc", {}).get("excerpt", doc_text)
        parts = [p.strip() for p in src.replace(";", ".").replace(",", ".").split(".") if len(p.strip()) > 3]
        return {"kind": "requirements", "items": parts[:10], "count": len(parts[:10])}
    if intent.intent_type == "summarize":
        reqs = prior_outputs.get("extract-requirements", {}).get("items", [])
        return {
            "kind": "summary",
            "title": intent.input_payload.get("title", intent.title),
            "requirement_count": len(reqs),
            "summary": f"Synthesized {len(reqs)} requirement(s): " + "; ".join(reqs[:5]),
        }
    if intent.intent_type == "generate_report":
        summary = prior_outputs.get("create-summary", {}).get("summary", "")
        return {
            "kind": "report",
            "title": intent.input_payload.get("title", intent.title),
            "report": f"Report generated for '{intent.title}'. {summary}".strip(),
        }
    return {"kind": "generic", "title": intent.title, "completed": True}


class WorkerPool:
    """Claims eligible intents via DB-backed leases and executes them concurrently."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        concurrency: int = 2,
        lease_ttl_sec: int = 60,
        intent_timeout_sec: float = 30.0,
        base_backoff_sec: float = 0.05,
        handler: IntentHandler | None = None,
        event_repo: ExecutionEventRepository | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._concurrency = max(1, int(concurrency))
        self._lease_ttl_sec = max(5, int(lease_ttl_sec))
        self._intent_timeout_sec = max(0.05, float(intent_timeout_sec))
        self._base_backoff_sec = max(0.0, float(base_backoff_sec))
        self._handler = handler or default_productivity_handler
        self._events = event_repo or ExecutionEventRepository()
        self._shutdown = asyncio.Event()

    def request_shutdown(self) -> None:
        self._shutdown.set()

    async def renew_lease(
        self,
        *,
        tenant_id: UUID,
        intent_id: UUID,
        lease_token: str,
    ) -> bool:
        """Renew an intent's WorkerLeaseRow heartbeat if still owned by `lease_token`."""
        now = datetime.now(timezone.utc)
        expires = now + timedelta(seconds=self._lease_ttl_sec)
        async with self._session_factory() as session:
            upd = await session.execute(
                update(WorkerLeaseRow)
                .where(
                    WorkerLeaseRow.tenant_id == tenant_id,
                    WorkerLeaseRow.intent_id == intent_id,
                    WorkerLeaseRow.lease_token == lease_token,
                )
                .values(heartbeat_at=now, expires_at=expires)
            )
            await session.commit()
            return (upd.rowcount or 0) == 1

    async def claim_next_intent(
        self,
        *,
        tenant_id: UUID,
        task_id: UUID,
        worker_id: str,
    ) -> tuple[AgentIntentRow, str, dict[str, dict[str, Any]]] | None:
        """Atomically claim one eligible intent whose dependencies have completed."""
        now = datetime.now(timezone.utc)
        async with self._session_factory() as session:
            all_intents = (
                await session.execute(
                    select(AgentIntentRow)
                    .where(AgentIntentRow.tenant_id == tenant_id, AgentIntentRow.task_id == task_id)
                    .order_by(AgentIntentRow.priority.asc(), AgentIntentRow.created_at.asc())
                )
            ).scalars().all()
            completed_outputs = {
                i.idempotency_key: dict(i.output_payload or {})
                for i in all_intents
                if i.status == "completed"
            }
            eligible_ids = []
            for candidate in all_intents:
                if candidate.status != "pending":
                    continue
                if candidate.next_retry_at is not None:
                    retry_at = candidate.next_retry_at
                    if retry_at.tzinfo is None:
                        retry_at = retry_at.replace(tzinfo=timezone.utc)
                    if retry_at > now:
                        continue
                deps = list(candidate.depends_on_json or [])
                if all(d in completed_outputs for d in deps):
                    eligible_ids.append(candidate.id)

        for intent_id in eligible_ids:
            async with self._session_factory() as session:
                claim_time = datetime.now(timezone.utc)
                # Atomic conditional UPDATE guarantees at most one worker claims a pending intent.
                upd = await session.execute(
                    update(AgentIntentRow)
                    .where(
                        AgentIntentRow.id == intent_id,
                        AgentIntentRow.tenant_id == tenant_id,
                        AgentIntentRow.status == "pending",
                    )
                    .values(status="claimed", attempts=AgentIntentRow.attempts + 1, updated_at=claim_time)
                )
                if (upd.rowcount or 0) != 1:
                    await session.rollback()
                    continue

                row = (
                    await session.execute(
                        select(AgentIntentRow).where(
                            AgentIntentRow.id == intent_id,
                            AgentIntentRow.tenant_id == tenant_id,
                        )
                    )
                ).scalar_one()

                lease_token = uuid4().hex
                lease = WorkerLeaseRow(
                    tenant_id=tenant_id,
                    intent_id=row.id,
                    worker_id=worker_id,
                    lease_token=lease_token,
                    acquired_at=claim_time,
                    heartbeat_at=claim_time,
                    expires_at=claim_time + timedelta(seconds=self._lease_ttl_sec),
                )
                session.add(lease)
                try:
                    await session.flush()
                except IntegrityError:
                    await session.rollback()
                    continue

                await self._events.append_event(
                    session,
                    tenant_id=tenant_id,
                    task_id=task_id,
                    actor=worker_id,
                    action="intent.claimed",
                    message=f"Claimed intent '{row.title}' (attempt {row.attempts}).",
                    payload={"intent_id": str(row.id), "attempt": row.attempts},
                )
                await session.commit()
                return row, lease_token, completed_outputs
        return None

    async def execute_one(
        self,
        *,
        tenant_id: UUID,
        task_id: UUID,
        worker_id: str,
    ) -> bool:
        """Claim and execute a single intent. Returns True if work was performed."""
        if self._shutdown.is_set():
            return False
        claimed = await self.claim_next_intent(tenant_id=tenant_id, task_id=task_id, worker_id=worker_id)
        if claimed is None:
            return False
        intent, lease_token, prior_outputs = claimed

        async with self._session_factory() as session:
            await self._events.append_event(
                session,
                tenant_id=tenant_id,
                task_id=task_id,
                actor=worker_id,
                action="worker.started",
                message=f"Executing intent '{intent.title}'.",
                payload={"intent_id": str(intent.id)},
            )
            await session.commit()

        output: dict[str, Any] | None = None
        error_text: str | None = None
        try:
            output = await asyncio.wait_for(
                self._handler(intent, prior_outputs),
                timeout=self._intent_timeout_sec,
            )
        except Exception as exc:
            error_text = f"{type(exc).__name__}: {exc}"

        async with self._session_factory() as session:
            lease_row = (
                await session.execute(
                    select(WorkerLeaseRow).where(
                        WorkerLeaseRow.intent_id == intent.id,
                        WorkerLeaseRow.lease_token == lease_token,
                        WorkerLeaseRow.tenant_id == tenant_id,
                    )
                )
            ).scalar_one_or_none()
            if lease_row is None:
                await self._events.append_event(
                    session,
                    tenant_id=tenant_id,
                    task_id=task_id,
                    level="warn",
                    actor=worker_id,
                    action="worker.lease_lost",
                    message=f"Dropped result for intent '{intent.title}': lease was expired or reassigned.",
                    payload={"intent_id": str(intent.id)},
                )
                await session.commit()
                return False

            row = (
                await session.execute(
                    select(AgentIntentRow).where(
                        AgentIntentRow.id == intent.id,
                        AgentIntentRow.tenant_id == tenant_id,
                    )
                )
            ).scalar_one()

            if error_text is None:
                row.status = "completed"
                row.output_payload = dict(output or {})
                row.last_error = None
                await self._events.append_event(
                    session,
                    tenant_id=tenant_id,
                    task_id=task_id,
                    actor=worker_id,
                    action="worker.completed",
                    message=f"Completed intent '{row.title}'.",
                    payload={"intent_id": str(row.id)},
                )
            else:
                row.last_error = error_text
                if row.attempts >= row.max_attempts:
                    row.status = "failed"
                else:
                    row.status = "pending"
                    delay = self._base_backoff_sec * (2 ** max(0, row.attempts - 1))
                    row.next_retry_at = datetime.now(timezone.utc) + timedelta(seconds=delay)
                await self._events.append_event(
                    session,
                    tenant_id=tenant_id,
                    task_id=task_id,
                    level="warn" if row.status == "pending" else "error",
                    actor=worker_id,
                    action="worker.failed",
                    message=f"Intent '{row.title}' failed (attempt {row.attempts}/{row.max_attempts}): {error_text}",
                    payload={"intent_id": str(row.id), "requeued": row.status == "pending"},
                )

            await session.execute(
                delete(WorkerLeaseRow).where(
                    WorkerLeaseRow.intent_id == intent.id,
                    WorkerLeaseRow.lease_token == lease_token,
                )
            )
            await session.commit()
        return True

    async def run_batch(self, *, tenant_id: UUID, task_id: UUID) -> int:
        """Run up to `concurrency` workers in parallel for one dispatch round."""
        results = await asyncio.gather(
            *[
                self.execute_one(tenant_id=tenant_id, task_id=task_id, worker_id=f"worker-{idx + 1}")
                for idx in range(self._concurrency)
            ]
        )
        return sum(1 for worked in results if worked)
