"""Phase I4 tests: trace propagation, Prometheus metrics, bounded labels, and execution budgets."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.runtime.dag_executor import DagWorkflowExecutor, build_dag_snapshot
from backend_api.runtime.durable_worker import claim_next_task
from backend_api.runtime.observability import (
    BudgetExhaustedError,
    ExecutionBudget,
    RuntimeMetrics,
    enforce_execution_budget,
    reset_trace_id,
    scrub_trace_payload,
    set_trace_id,
)
from backend_api.runtime.usage_service import record_provider_usage
from backend_api.shared.database import Base, ExecutionEventRow, TaskSessionRow, Tenant
from backend_api.shared.execution_event_repository import ExecutionEventRepository


async def _make_session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def _seed_tenant_and_task(sf, *, name: str, dag: dict | None = None, trace_id: str | None = None):
    tid = uuid4()
    task_id = uuid4()
    now = datetime.now(timezone.utc)
    cp: dict = {}
    if dag is not None:
        cp["dag"] = dag
    if trace_id is not None:
        cp["trace_id"] = trace_id
    async with sf() as session:
        session.add(Tenant(id=str(tid), name=f"{name}-{tid.hex[:6]}"))
        await session.flush()
        session.add(
            TaskSessionRow(
                id=task_id,
                tenant_id=tid,
                title=f"I4 task {name}",
                priority="medium",
                status="queued",
                progress=0,
                agent_key="dag-executor",
                checkpoint=cp,
                created_at=now,
                updated_at=now,
            )
        )
        await session.commit()
    return tid, task_id


def test_metrics_prometheus_format_and_bounded_labels():
    m = RuntimeMetrics()
    m.set_queue_depth(5)
    m.set_active_workers(2)
    m.inc_task("completed")
    m.inc_task("arbitrary-secret-task-name")  # must normalize to bounded label
    m.inc_lease_event("claimed")
    m.inc_provider_call("openai", "fallback")
    m.inc_provider_call("tenant-1234-key", "bad-outcome")  # bounded to other / error
    m.inc_budget_exhausted("task_tokens")
    m.observe_dag_execution("completed", 1.25)
    m.observe_planner_latency(0.42)

    out = m.render_prometheus()
    assert "# TYPE phantomnet_queue_depth gauge" in out
    assert "phantomnet_queue_depth 5" in out
    assert "phantomnet_active_workers 2" in out
    assert 'phantomnet_tasks_total{status="completed"} 1' in out
    assert 'phantomnet_tasks_total{status="failed"} 1' in out
    assert 'phantomnet_provider_calls_total{provider="openai",outcome="fallback"} 1' in out
    assert 'phantomnet_provider_calls_total{provider="other",outcome="error"} 1' in out
    assert 'phantomnet_budget_exhausted_total{reason="task_tokens"} 1' in out
    assert "phantomnet_dag_duration_seconds_count 1" in out
    assert "phantomnet_planner_latency_seconds_count 1" in out
    assert "arbitrary-secret-task-name" not in out
    assert "tenant-1234-key" not in out


def test_scrub_trace_payload_redacts_secrets():
    cleaned = scrub_trace_payload(
        {
            "authorization": "Bearer eyJabc.def.ghi",
            "api_key": "sk-supersecret1234567890",
            "nested": {"note": "error using sk-1234567890abcdef1234"},
        }
    )
    assert cleaned["authorization"] == "[REDACTED]"
    assert cleaned["api_key"] == "[REDACTED]"
    assert "sk-1234567890" not in cleaned["nested"]["note"]


@pytest.mark.asyncio
async def test_trace_propagation_across_worker_and_event_scrubbing():
    engine, sf = await _make_session_factory()
    try:
        tid, task_id = await _seed_tenant_and_task(sf, name="trace", trace_id="trc_fixed_12345")
        claimed = await claim_next_task(sf, worker_id="w-trace-1", lease_ttl_sec=30, tenant_id=tid)
        assert claimed is not None

        tok = set_trace_id("trc_fixed_12345")
        try:
            async with sf() as session:
                await ExecutionEventRepository().append_event(
                    session,
                    tenant_id=tid,
                    task_id=task_id,
                    actor="worker",
                    action="custom.step",
                    message="step",
                    payload={"api_key": "sk-should-be-redacted-12345"},
                )
                await session.commit()
        finally:
            reset_trace_id(tok)

        async with sf() as session:
            events = (
                await session.execute(
                    select(ExecutionEventRow).where(
                        ExecutionEventRow.tenant_id == tid,
                        ExecutionEventRow.task_id == task_id,
                    )
                )
            ).scalars().all()
        assert len(events) >= 2
        assert all((ev.payload or {}).get("trace_id") == "trc_fixed_12345" for ev in events)
        custom = next(ev for ev in events if ev.action == "custom.step")
        assert custom.payload["api_key"] == "[REDACTED]"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_dag_trace_continuity_and_workflow_duration_budget():
    engine, sf = await _make_session_factory()
    try:
        dag = build_dag_snapshot(
            [{"node_key": "s1", "node_type": "task"}, {"node_key": "s2", "node_type": "task"}],
            [{"source_node_key": "s1", "target_node_key": "s2"}],
        )
        tid, task_id = await _seed_tenant_and_task(sf, name="dag-budget", dag=dag, trace_id="trc_dag_999")

        async def slow_handler(node, upstream):
            await asyncio.sleep(0.08)
            return {"ok": True}

        res = await DagWorkflowExecutor(sf, node_handler=slow_handler).execute_task(
            tenant_id=tid,
            task_id=task_id,
            budget=ExecutionBudget(max_workflow_duration_sec=0.05),
        )
        assert res.status == "failed"
        assert res.checkpoint["budget_status"]["status"] == "exhausted"
        assert res.checkpoint["budget_status"]["reason"] == "workflow_duration"

        async with sf() as session:
            events = (
                await session.execute(
                    select(ExecutionEventRow).where(
                        ExecutionEventRow.tenant_id == tid,
                        ExecutionEventRow.task_id == task_id,
                    )
                )
            ).scalars().all()
        actions = [e.action for e in events]
        assert "workflow.budget_exhausted" in actions
        assert all((e.payload or {}).get("trace_id") == "trc_dag_999" for e in events)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_budget_isolation_turn_timeout_and_no_double_count():
    engine, sf = await _make_session_factory()
    try:
        tid_a, task_a = await _seed_tenant_and_task(sf, name="tenant-a")
        tid_b, task_b = await _seed_tenant_and_task(sf, name="tenant-b")

        async with sf() as session:
            await record_provider_usage(
                session,
                tenant_id=tid_a,
                task_id=task_a,
                provider="openai",
                model="gpt-4o-mini",
                input_tokens=600,
                output_tokens=500,
            )
            await session.commit()

        budget = ExecutionBudget(
            max_task_duration_sec=10.0,
            max_agent_turns=5,
            max_task_tokens=1000,
            max_tenant_tokens=1000,
        )

        # Tenant A is exhausted (1100 >= 1000)
        async with sf() as session:
            row_a = (await session.execute(select(TaskSessionRow).where(TaskSessionRow.id == task_a))).scalar_one()
            with pytest.raises(BudgetExhaustedError) as exc_info:
                await enforce_execution_budget(session, tenant_id=tid_a, task=row_a, budget=budget, turns_used=1, elapsed_sec=1.0)
            assert exc_info.value.reason == "tenant_tokens"

            # Checking again does not mutate or double-count usage
            row_b = (await session.execute(select(TaskSessionRow).where(TaskSessionRow.id == task_b))).scalar_one()
            ok_b = await enforce_execution_budget(session, tenant_id=tid_b, task=row_b, budget=budget, turns_used=1, elapsed_sec=1.0)
            assert ok_b["tenant_tokens"] == 0
            assert ok_b["task_tokens"] == 0

            # Turn limit enforcement
            with pytest.raises(BudgetExhaustedError) as exc_turns:
                await enforce_execution_budget(session, tenant_id=tid_b, task=row_b, budget=budget, turns_used=5, elapsed_sec=1.0)
            assert exc_turns.value.reason == "turns"

            # Duration timeout enforcement
            with pytest.raises(BudgetExhaustedError) as exc_dur:
                await enforce_execution_budget(session, tenant_id=tid_b, task=row_b, budget=budget, turns_used=1, elapsed_sec=12.0)
            assert exc_dur.value.reason == "duration"
    finally:
        await engine.dispose()
