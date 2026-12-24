"""Phase I3 tests: DAG workflow validation, parallel execution, failure policies, resume & cancel."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.runtime.dag_executor import (
    DagWorkflowExecutor,
    WorkflowValidationError,
    build_dag_snapshot,
    validate_workflow_dag,
)
from backend_api.runtime.engine import AutonomousEngine
from backend_api.shared.database import (
    Base,
    ExecutionEventRow,
    TaskSessionRow,
    Tenant,
)


async def _make_session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def _seed_task(sf, *, dag: dict, status: str = "queued"):
    tid = uuid4()
    task_id = uuid4()
    now = datetime.now(timezone.utc)
    async with sf() as session:
        session.add(Tenant(id=str(tid), name=f"i3-tenant-{tid.hex[:8]}"))
        await session.flush()
        session.add(
            TaskSessionRow(
                id=task_id,
                tenant_id=tid,
                title="DAG test run",
                priority="medium",
                status=status,
                progress=0,
                agent_key="dag-executor",
                checkpoint={"dag": dag},
                created_at=now,
                updated_at=now,
            )
        )
        await session.commit()
    return tid, task_id


def test_validate_dag_rejects_cycles_self_loops_and_bad_refs():
    # Cycle: a -> b -> c -> a
    res = validate_workflow_dag(
        [{"node_key": "a"}, {"node_key": "b"}, {"node_key": "c"}],
        [
            {"source_node_key": "a", "target_node_key": "b"},
            {"source_node_key": "b", "target_node_key": "c"},
            {"source_node_key": "c", "target_node_key": "a"},
        ],
    )
    assert res.valid is False
    assert res.cycle_nodes == ["a", "b", "c"]

    # Self-loop
    res_self = validate_workflow_dag(
        [{"node_key": "a"}],
        [{"source_node_key": "a", "target_node_key": "a"}],
    )
    assert res_self.valid is False
    assert any("Self-loop" in e for e in res_self.errors)

    # Duplicate node key, missing edge endpoint, unsupported node_type
    res_bad = validate_workflow_dag(
        [
            {"node_key": "a", "node_type": "invalid_type"},
            {"node_key": "a", "node_type": "task"},
        ],
        [{"source_node_key": "a", "target_node_key": "missing"}],
    )
    assert res_bad.valid is False
    assert any("Duplicate" in e for e in res_bad.errors)
    assert any("Unsupported node_type" in e for e in res_bad.errors)
    assert any("does not exist" in e for e in res_bad.errors)


def test_validate_dag_diamond_layers():
    res = validate_workflow_dag(
        [
            {"node_key": "start", "node_type": "start"},
            {"node_key": "branch_b", "node_type": "task"},
            {"node_key": "branch_a", "node_type": "task"},
            {"node_key": "join", "node_type": "summary"},
        ],
        [
            {"source_node_key": "start", "target_node_key": "branch_a"},
            {"source_node_key": "start", "target_node_key": "branch_b"},
            {"source_node_key": "branch_a", "target_node_key": "join"},
            {"source_node_key": "branch_b", "target_node_key": "join"},
        ],
    )
    assert res.valid is True
    assert res.layers == [["start"], ["branch_a", "branch_b"], ["join"]]


@pytest.mark.asyncio
async def test_diamond_parallel_execution_and_output_passing():
    engine, sf = await _make_session_factory()
    try:
        dag = build_dag_snapshot(
            [
                {"node_key": "start", "node_type": "start", "label": "Start"},
                {"node_key": "left", "node_type": "task", "label": "Left"},
                {"node_key": "right", "node_type": "task", "label": "Right"},
                {"node_key": "join", "node_type": "summary", "label": "Join"},
            ],
            [
                {"source_node_key": "start", "target_node_key": "left"},
                {"source_node_key": "start", "target_node_key": "right"},
                {"source_node_key": "left", "target_node_key": "join"},
                {"source_node_key": "right", "target_node_key": "join"},
            ],
        )
        tid, task_id = await _seed_task(sf, dag=dag)

        seen_upstream = {}
        active = 0
        max_active = 0

        async def handler(node, upstream):
            nonlocal active, max_active
            key = node["node_key"]
            seen_upstream[key] = sorted(upstream.keys())
            active += 1
            max_active = max(max_active, active)
            if key in {"left", "right"}:
                await asyncio.sleep(0.05)
            active -= 1
            return {"value": f"out:{key}"}

        executor = DagWorkflowExecutor(sf, node_handler=handler, max_concurrency=4)
        task = await executor.execute_task(tenant_id=tid, task_id=task_id)

        assert task.status == "completed"
        assert task.progress == 100
        assert max_active == 2
        assert seen_upstream == {
            "start": [],
            "left": ["start"],
            "right": ["start"],
            "join": ["left", "right"],
        }

        async with sf() as session:
            events = (
                await session.execute(
                    select(ExecutionEventRow.action).where(
                        ExecutionEventRow.tenant_id == tid,
                        ExecutionEventRow.task_id == task_id,
                    )
                )
            ).scalars().all()
        assert "workflow.started" in events
        assert "workflow.completed" in events
        assert events.count("workflow.node_completed") == 4
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_failure_policies_fail_fast_vs_continue_on_error():
    engine, sf = await _make_session_factory()
    try:
        nodes = [
            {"node_key": "a", "node_type": "task"},
            {"node_key": "b", "node_type": "task"},
            {"node_key": "c", "node_type": "task"},  # downstream of a
            {"node_key": "d", "node_type": "task"},  # downstream of b
        ]
        edges = [
            {"source_node_key": "a", "target_node_key": "c"},
            {"source_node_key": "b", "target_node_key": "d"},
        ]

        async def fail_a(node, upstream):
            if node["node_key"] == "a":
                raise RuntimeError("boom")
            return {"ok": True}

        # fail_fast: c skipped AND d skipped
        tid1, task1 = await _seed_task(sf, dag=build_dag_snapshot(nodes, edges, failure_policy="fail_fast"))
        res1 = await DagWorkflowExecutor(sf, node_handler=fail_a).execute_task(tenant_id=tid1, task_id=task1)
        assert res1.status == "failed"
        st1 = res1.checkpoint["dag"]["node_states"]
        assert st1["a"]["status"] == "failed"
        assert st1["c"]["status"] == "skipped"
        assert st1["d"]["status"] == "skipped"

        # continue_on_error: c skipped, independent branch b->d completes, final task still failed honestly
        tid2, task2 = await _seed_task(sf, dag=build_dag_snapshot(nodes, edges, failure_policy="continue_on_error"))
        res2 = await DagWorkflowExecutor(sf, node_handler=fail_a).execute_task(tenant_id=tid2, task_id=task2)
        assert res2.status == "failed"
        st2 = res2.checkpoint["dag"]["node_states"]
        assert st2["a"]["status"] == "failed"
        assert st2["c"]["status"] == "skipped"
        assert st2["b"]["status"] == "completed"
        assert st2["d"]["status"] == "completed"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_resume_skips_completed_nodes_and_engine_dispatches_dag():
    engine, sf = await _make_session_factory()
    try:
        dag = build_dag_snapshot(
            [{"node_key": "n1", "node_type": "task"}, {"node_key": "n2", "node_type": "task"}],
            [{"source_node_key": "n1", "target_node_key": "n2"}],
        )
        # Simulate prior completed node before restart/resume
        dag["node_states"]["n1"]["status"] = "completed"
        dag["node_states"]["n1"]["output"] = {"cached": True}
        dag["node_states"]["n1"]["attempts"] = 1

        tid, task_id = await _seed_task(sf, dag=dag, status="queued")
        calls: list[str] = []

        async def track(node, upstream):
            calls.append(node["node_key"])
            assert upstream == {"n1": {"cached": True}}
            return {"done": True}

        res = await DagWorkflowExecutor(sf, node_handler=track).execute_task(tenant_id=tid, task_id=task_id)
        assert res.status == "completed"
        assert calls == ["n2"]  # n1 was NOT re-executed

        # Verify AutonomousEngine dispatches checkpoint["dag"] automatically
        dag2 = build_dag_snapshot([{"node_key": "only", "node_type": "task"}], [])
        tid2, task_id2 = await _seed_task(sf, dag=dag2, status="queued")
        auto_res = await AutonomousEngine(sf).run_task(tenant_id=tid2, task_id=task_id2)
        assert auto_res.status == "completed"
        assert auto_res.checkpoint["dag"]["node_states"]["only"]["output"]["execution_mode"] == "deterministic_simulation"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_cooperative_cancellation_mid_dag():
    engine, sf = await _make_session_factory()
    try:
        dag = build_dag_snapshot(
            [{"node_key": "n1", "node_type": "task"}, {"node_key": "n2", "node_type": "task"}],
            [{"source_node_key": "n1", "target_node_key": "n2"}],
        )
        tid, task_id = await _seed_task(sf, dag=dag, status="cancelling")
        res = await DagWorkflowExecutor(sf).execute_task(tenant_id=tid, task_id=task_id)
        assert res.status == "cancelled"
        assert res.checkpoint["dag"]["node_states"]["n1"]["status"] == "pending"
    finally:
        await engine.dispose()


def test_build_dag_snapshot_rejects_invalid_failure_policy():
    with pytest.raises(WorkflowValidationError):
        build_dag_snapshot([{"node_key": "n1"}], [], failure_policy="ignore_everything")  # type: ignore[arg-type]
