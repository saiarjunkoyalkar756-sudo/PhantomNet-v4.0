"""Event-driven Autonomous Execution Engine with budgets, cancellation, and recovery."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend_api.runtime.graph_sync import sync_task_to_dual_graphs
from backend_api.runtime.manager import PlatformManager
from backend_api.runtime.observability import (
    BudgetExhaustedError,
    ExecutionBudget,
    enforce_execution_budget,
    runtime_metrics,
)
from backend_api.runtime.planner import AutonomousPlanner, compute_open_fingerprint
from backend_api.runtime.worker import WorkerPool
from backend_api.shared.database import AgentIntentRow, MemoryRecordRow, TaskSessionRow


class AutonomousEngine:
    """Runs the persistent planner <-> worker loop with strict execution budgets."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        manager: PlatformManager | None = None,
        planner: AutonomousPlanner | None = None,
        worker_pool: WorkerPool | None = None,
        max_iterations: int = 12,
        max_duration_sec: float = 60.0,
        no_progress_limit: int = 4,
        budget: ExecutionBudget | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._manager = manager or PlatformManager()
        self._planner = planner or AutonomousPlanner()
        self._workers = worker_pool or WorkerPool(session_factory)
        self._max_iterations = max(1, int(max_iterations))
        self._max_duration_sec = max(0.5, float(max_duration_sec))
        self._no_progress_limit = max(1, int(no_progress_limit))
        self._budget = budget

    async def run_task(self, *, tenant_id: UUID, task_id: UUID) -> TaskSessionRow:
        """Execute a task until completion, failure, pause, cancellation, or budget limit."""
        started = time.monotonic()
        no_progress_rounds = 0
        last_quiet_fp: str | None = None

        async with self._session_factory() as session:
            await self._manager.recover_expired_leases(session, tenant_id=tenant_id)
            task = await self._manager.get_task(session, tenant_id=tenant_id, task_id=task_id)
            if isinstance((task.checkpoint or {}).get("dag"), dict) and (task.checkpoint or {}).get("dag"):
                from backend_api.runtime.dag_executor import DagWorkflowExecutor

                dag_exec = DagWorkflowExecutor(self._session_factory, manager=self._manager)
                return await dag_exec.execute_task(tenant_id=tenant_id, task_id=task_id)
            if task.status in {"pending", "created"}:
                task = await self._manager.transition_task(
                    session, tenant_id=tenant_id, task_id=task_id, next_status="queued", reason="Engine started task."
                )
            if task.status == "queued":
                task = await self._manager.transition_task(
                    session, tenant_id=tenant_id, task_id=task_id, next_status="planning", reason="Planner waking up."
                )
            await session.commit()

        for _iteration in range(self._max_iterations):
            if time.monotonic() - started > self._max_duration_sec:
                async with self._session_factory() as session:
                    task = await self._manager.transition_task(
                        session, tenant_id=tenant_id, task_id=task_id, next_status="failed", reason="Execution duration budget exceeded."
                    )
                    runtime_metrics.inc_budget_exhausted("duration")
                    runtime_metrics.inc_task("budget_exhausted")
                    await session.commit()
                    return task

            async with self._session_factory() as session:
                task = await self._manager.get_task(session, tenant_id=tenant_id, task_id=task_id)
                if task.status == "cancelling":
                    task = await self._manager.transition_task(
                        session, tenant_id=tenant_id, task_id=task_id, next_status="cancelled", reason="Task cancelled cooperatively."
                    )
                    runtime_metrics.inc_task("cancelled")
                    await session.commit()
                    return task
                if task.status in {"paused", "cancelled", "completed", "failed", "waiting_for_input"}:
                    return task

                effective_budget = self._budget or ExecutionBudget.from_dict((task.checkpoint or {}).get("budget"))
                try:
                    budget_status = await enforce_execution_budget(
                        session,
                        tenant_id=tenant_id,
                        task=task,
                        budget=effective_budget,
                        turns_used=_iteration,
                        elapsed_sec=time.monotonic() - started,
                        is_workflow=False,
                    )
                    cp = dict(task.checkpoint or {})
                    cp["budget_status"] = budget_status
                    task.checkpoint = cp
                except BudgetExhaustedError as exc:
                    cp = dict(task.checkpoint or {})
                    cp["budget_status"] = {"status": "exhausted", "reason": exc.reason, "message": str(exc)}
                    task.checkpoint = cp
                    task.summary = f"Budget exhausted ({exc.reason}): {exc}"
                    task = await self._manager.transition_task(
                        session, tenant_id=tenant_id, task_id=task_id, next_status="failed", reason=task.summary
                    )
                    await self._manager._events.append_event(
                        session,
                        tenant_id=tenant_id,
                        task_id=task_id,
                        session_id=task.agent_session_id,
                        actor="engine",
                        action="task.budget_exhausted",
                        level="error",
                        message=task.summary,
                        payload={"reason": exc.reason, "turns_used": _iteration},
                    )
                    runtime_metrics.inc_task("budget_exhausted")
                    await session.commit()
                    return task

                intents = (
                    await session.execute(
                        select(AgentIntentRow).where(
                            AgentIntentRow.tenant_id == tenant_id,
                            AgentIntentRow.task_id == task_id,
                        )
                    )
                ).scalars().all()
                has_unfinished = any(i.status in {"pending", "claimed"} for i in intents)
                current_fp = compute_open_fingerprint(list(intents))
                if intents and has_unfinished and current_fp == last_quiet_fp:
                    # Quiet mode: skip redundant planner wake-up while work is unchanged in flight
                    decision = None
                else:
                    decision = await self._planner.plan_next(session, tenant_id=tenant_id, task=task)
                    intents = (
                        await session.execute(
                            select(AgentIntentRow).where(
                                AgentIntentRow.tenant_id == tenant_id,
                                AgentIntentRow.task_id == task_id,
                            )
                        )
                    ).scalars().all()
                    last_quiet_fp = compute_open_fingerprint(list(intents))
                    await sync_task_to_dual_graphs(session, tenant_id=tenant_id, task=task, intents=list(intents))

                if decision is not None and decision.complete:
                    task.progress = 100
                    task.summary = decision.summary or task.summary
                    mem_title = f"Completed: {task.title[:120]}"
                    existing_mem = (
                        await session.execute(
                            select(MemoryRecordRow.id).where(
                                MemoryRecordRow.tenant_id == tenant_id,
                                MemoryRecordRow.source_session_id == task.agent_session_id,
                                MemoryRecordRow.title == mem_title,
                            )
                        )
                    ).scalar_one_or_none()
                    if existing_mem is None:
                        session.add(
                            MemoryRecordRow(
                                tenant_id=tenant_id,
                                source_session_id=task.agent_session_id,
                                memory_type="episodic",
                                title=mem_title,
                                content=decision.summary or f"Completed {len(intents)} intents.",
                                tags=["runtime", "completed"],
                                confidence=1.0,
                            )
                        )
                    task = await self._manager.transition_task(
                        session, tenant_id=tenant_id, task_id=task_id, next_status="completed", reason="All planned intents completed."
                    )
                    await session.commit()
                    return task

                if task.status == "planning":
                    task = await self._manager.transition_task(
                        session, tenant_id=tenant_id, task_id=task_id, next_status="running", reason="Dispatching intents to worker pool."
                    )
                await session.commit()

            worked = await self._workers.run_batch(tenant_id=tenant_id, task_id=task_id)

            async with self._session_factory() as session:
                intents = (
                    await session.execute(
                        select(AgentIntentRow).where(
                            AgentIntentRow.tenant_id == tenant_id,
                            AgentIntentRow.task_id == task_id,
                        )
                    )
                ).scalars().all()
                task = await self._manager.get_task(session, tenant_id=tenant_id, task_id=task_id)
                total = len(intents)
                done = sum(1 for i in intents if i.status == "completed")
                failed = sum(1 for i in intents if i.status == "failed")
                if total > 0:
                    task.progress = int((done / total) * 100)
                await sync_task_to_dual_graphs(session, tenant_id=tenant_id, task=task, intents=list(intents))

                if failed > 0 and not any(i.status in {"pending", "claimed"} for i in intents):
                    task = await self._manager.transition_task(
                        session, tenant_id=tenant_id, task_id=task_id, next_status="failed", reason=f"{failed} intent(s) failed permanently."
                    )
                    await session.commit()
                    return task
                await session.commit()

            if worked == 0:
                now_utc = datetime.now(timezone.utc)
                waiting_backoff = False
                for i in intents:
                    if i.status == "pending" and i.next_retry_at is not None:
                        ra = i.next_retry_at if i.next_retry_at.tzinfo is not None else i.next_retry_at.replace(tzinfo=timezone.utc)
                        if ra > now_utc:
                            waiting_backoff = True
                            break
                if not waiting_backoff:
                    no_progress_rounds += 1
                    if no_progress_rounds >= self._no_progress_limit:
                        async with self._session_factory() as session:
                            task = await self._manager.transition_task(
                                session, tenant_id=tenant_id, task_id=task_id, next_status="failed", reason="No-progress limit reached."
                            )
                            await session.commit()
                            return task
                await asyncio.sleep(0.05)
            else:
                no_progress_rounds = 0

        async with self._session_factory() as session:
            task = await self._manager.transition_task(
                session, tenant_id=tenant_id, task_id=task_id, next_status="failed", reason="Max iterations budget exceeded."
            )
            await session.commit()
            return task
