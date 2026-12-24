"""Phase I3: Persistent DAG Workflow Validator & Parallel Executor.

Reuses `TaskSessionRow.checkpoint["dag"]`, `PlatformManager`, and append-only
`ExecutionEventRepository` — zero database migrations required.

All built-in node handlers are safe, deterministic, and simulation-only: no shell
execution, no live network enforcement, and no arbitrary code evaluation.
"""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend_api.runtime.manager import PlatformManager
from backend_api.runtime.observability import (
    BudgetExhaustedError,
    ExecutionBudget,
    enforce_execution_budget,
    ensure_trace_id,
    reset_trace_id,
    runtime_metrics,
    set_trace_id,
)
from backend_api.shared.database import TaskSessionRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository

FailurePolicy = Literal["fail_fast", "continue_on_error"]
NodeStatus = Literal["pending", "running", "completed", "failed", "skipped", "cancelled"]

SUPPORTED_NODE_TYPES: frozenset[str] = frozenset(
    {
        "trigger",
        "start",
        "task",
        "subtask",
        "agent",
        "tool",
        "condition",
        "approval",
        "summary",
        "end",
    }
)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class WorkflowValidationError(ValueError):
    """Raised when a workflow definition is not a valid executable DAG."""

    def __init__(self, message: str, *, errors: list[str] | None = None, cycle_nodes: list[str] | None = None) -> None:
        super().__init__(message)
        self.errors = list(errors or [message])
        self.cycle_nodes = list(cycle_nodes or [])


@dataclass(frozen=True)
class DagValidationResult:
    valid: bool
    node_count: int
    edge_count: int
    layers: list[list[str]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    cycle_nodes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "node_count": self.node_count,
            "edge_count": self.edge_count,
            "layers": [list(layer) for layer in self.layers],
            "errors": list(self.errors),
            "cycle_nodes": list(self.cycle_nodes),
        }


def validate_workflow_dag(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> DagValidationResult:
    """Validate nodes/edges for DAG correctness and compute deterministic execution layers."""
    errors: list[str] = []
    node_map: dict[str, dict[str, Any]] = {}

    if not nodes:
        errors.append("Workflow must contain at least one node.")
        return DagValidationResult(valid=False, node_count=0, edge_count=len(edges), errors=errors)

    for raw in nodes:
        key = str(raw.get("node_key") or "").strip()
        if not key:
            errors.append("Every node must have a non-empty 'node_key'.")
            continue
        if key in node_map:
            errors.append(f"Duplicate node_key '{key}'.")
            continue
        node_type = str(raw.get("node_type") or "subtask").strip().lower()
        if node_type not in SUPPORTED_NODE_TYPES:
            errors.append(f"Unsupported node_type '{node_type}' on node '{key}'.")
        node_map[key] = raw

    adj: dict[str, list[str]] = defaultdict(list)
    indegree: dict[str, int] = {k: 0 for k in node_map}
    seen_edges: set[tuple[str, str]] = set()

    for raw in edges:
        src = str(raw.get("source_node_key") or "").strip()
        dst = str(raw.get("target_node_key") or "").strip()
        if not src or not dst:
            errors.append("Every edge must define non-empty 'source_node_key' and 'target_node_key'.")
            continue
        if src == dst:
            errors.append(f"Self-loop detected on node '{src}'.")
            continue
        if src not in node_map:
            errors.append(f"Edge source '{src}' does not exist in nodes.")
            continue
        if dst not in node_map:
            errors.append(f"Edge target '{dst}' does not exist in nodes.")
            continue
        if (src, dst) in seen_edges:
            errors.append(f"Duplicate edge '{src}' -> '{dst}'.")
            continue
        seen_edges.add((src, dst))
        adj[src].append(dst)
        indegree[dst] += 1

    if errors:
        return DagValidationResult(
            valid=False,
            node_count=len(nodes),
            edge_count=len(edges),
            errors=errors,
        )

    # Kahn's algorithm grouped by topological depth layer for bounded parallel execution
    current = sorted(k for k, deg in indegree.items() if deg == 0)
    layers: list[list[str]] = []
    visited = 0
    while current:
        layers.append(current)
        next_level: list[str] = []
        for node_key in current:
            visited += 1
            for nbr in sorted(adj.get(node_key, [])):
                indegree[nbr] -= 1
                if indegree[nbr] == 0:
                    next_level.append(nbr)
        current = sorted(next_level)

    if visited != len(node_map):
        cycle_nodes = sorted(k for k, deg in indegree.items() if deg > 0)
        return DagValidationResult(
            valid=False,
            node_count=len(node_map),
            edge_count=len(seen_edges),
            errors=[f"Workflow graph contains a cycle involving: {', '.join(cycle_nodes)}."],
            cycle_nodes=cycle_nodes,
        )

    return DagValidationResult(
        valid=True,
        node_count=len(node_map),
        edge_count=len(seen_edges),
        layers=layers,
    )


def build_dag_snapshot(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    *,
    failure_policy: FailurePolicy = "fail_fast",
) -> dict[str, Any]:
    """Validate and serialize a workflow DAG into a resumable task checkpoint payload."""
    validation = validate_workflow_dag(nodes, edges)
    if not validation.valid:
        raise WorkflowValidationError(
            validation.errors[0],
            errors=validation.errors,
            cycle_nodes=validation.cycle_nodes,
        )
    if failure_policy not in ("fail_fast", "continue_on_error"):
        raise WorkflowValidationError(f"Unsupported failure_policy '{failure_policy}'.")

    clean_nodes = [
        {
            "node_key": str(n["node_key"]).strip(),
            "node_type": str(n.get("node_type") or "subtask").strip().lower(),
            "label": str(n.get("label") or n["node_key"]).strip(),
            "attributes": dict(n.get("attributes") or {}),
        }
        for n in nodes
    ]
    clean_edges = [
        {
            "source_node_key": str(e["source_node_key"]).strip(),
            "target_node_key": str(e["target_node_key"]).strip(),
            "relation": str(e.get("relation") or "depends_on").strip(),
        }
        for e in edges
    ]
    node_states = {
        n["node_key"]: {
            "status": "pending",
            "output": None,
            "error": None,
            "started_at": None,
            "completed_at": None,
            "attempts": 0,
        }
        for n in clean_nodes
    }
    return {
        "nodes": clean_nodes,
        "edges": clean_edges,
        "layers": validation.layers,
        "failure_policy": failure_policy,
        "node_states": node_states,
        "created_at": _utc_iso(),
    }


def _downstream_nodes(start: str, edges: list[dict[str, Any]]) -> set[str]:
    adj: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        adj[e["source_node_key"]].append(e["target_node_key"])
    visited: set[str] = set()
    queue: deque[str] = deque(adj.get(start, []))
    while queue:
        cur = queue.popleft()
        if cur in visited:
            continue
        visited.add(cur)
        for nxt in adj.get(cur, []):
            if nxt not in visited:
                queue.append(nxt)
    return visited


def _upstream_nodes(target: str, edges: list[dict[str, Any]]) -> list[str]:
    return sorted(e["source_node_key"] for e in edges if e["target_node_key"] == target)


NodeHandler = Callable[[dict[str, Any], dict[str, Any]], Awaitable[dict[str, Any]]]


async def default_safe_node_handler(node: dict[str, Any], upstream_outputs: dict[str, Any]) -> dict[str, Any]:
    """Deterministic, simulation-only handler for generic productivity DAG nodes."""
    node_type = node.get("node_type", "subtask")
    label = node.get("label", node.get("node_key"))
    return {
        "node_key": node["node_key"],
        "node_type": node_type,
        "label": label,
        "execution_mode": "deterministic_simulation",
        "upstream_keys": sorted(upstream_outputs.keys()),
        "summary": f"Executed '{label}' ({node_type}) with {len(upstream_outputs)} upstream input(s).",
    }


class DagWorkflowExecutor:
    """Executes a validated DAG snapshot persisted inside `TaskSessionRow.checkpoint['dag']`."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        manager: PlatformManager | None = None,
        event_repo: ExecutionEventRepository | None = None,
        node_handler: NodeHandler | None = None,
        max_concurrency: int = 4,
    ) -> None:
        self._session_factory = session_factory
        self._manager = manager or PlatformManager()
        self._events = event_repo or ExecutionEventRepository()
        self._handler = node_handler or default_safe_node_handler
        self._max_concurrency = max(1, int(max_concurrency))

    async def execute_task(
        self,
        *,
        tenant_id: UUID,
        task_id: UUID,
        budget: ExecutionBudget | None = None,
    ) -> TaskSessionRow:
        """Run or resume a task whose checkpoint contains a `'dag'` snapshot."""
        started_monotonic = time.monotonic()
        return await self._execute_task_inner(
            tenant_id=tenant_id,
            task_id=task_id,
            budget=budget,
            started_monotonic=started_monotonic,
        )

    async def _execute_task_inner(
        self,
        *,
        tenant_id: UUID,
        task_id: UUID,
        budget: ExecutionBudget | None,
        started_monotonic: float,
    ) -> TaskSessionRow:
        trace_token = None
        async with self._session_factory() as session:
            task = await self._manager.get_task(session, tenant_id=tenant_id, task_id=task_id)
            cp = dict(task.checkpoint or {})
            dag = dict(cp.get("dag") or {})
            if not dag:
                raise WorkflowValidationError("Task does not contain a persisted DAG snapshot in checkpoint['dag'].")

            trace_id = ensure_trace_id(cp.get("trace_id"))
            trace_token = set_trace_id(trace_id)
            if cp.get("trace_id") != trace_id:
                cp["trace_id"] = trace_id
                task.checkpoint = cp

            effective_budget = budget or ExecutionBudget.from_dict(cp.get("budget"))

            if task.status in {"pending", "created"}:
                task = await self._manager.transition_task(
                    session, tenant_id=tenant_id, task_id=task_id, next_status="queued", reason="DAG workflow queued."
                )
            if task.status in {"queued", "planning"}:
                task = await self._manager.transition_task(
                    session, tenant_id=tenant_id, task_id=task_id, next_status="running", reason="DAG workflow started."
                )
            if task.status in {"paused", "cancelled", "completed", "failed"}:
                if trace_token is not None:
                    reset_trace_id(trace_token)
                return task

            await self._events.append_event(
                session,
                tenant_id=tenant_id,
                task_id=task_id,
                session_id=task.agent_session_id,
                actor="dag-executor",
                action="workflow.started",
                message=f"Starting DAG workflow with {len(dag.get('nodes', []))} node(s) across {len(dag.get('layers', []))} layer(s).",
                payload={"failure_policy": dag.get("failure_policy", "fail_fast"), "trace_id": trace_id},
            )
            await session.commit()

        try:
            return await self._execute_layers(
                tenant_id=tenant_id,
                task_id=task_id,
                dag=dag,
                effective_budget=effective_budget,
                started_monotonic=started_monotonic,
                trace_id=trace_id,
            )
        finally:
            if trace_token is not None:
                reset_trace_id(trace_token)

    async def _execute_layers(
        self,
        *,
        tenant_id: UUID,
        task_id: UUID,
        dag: dict[str, Any],
        effective_budget: ExecutionBudget,
        started_monotonic: float,
        trace_id: str,
    ) -> TaskSessionRow:

        nodes_by_key = {n["node_key"]: n for n in dag.get("nodes", [])}
        edges = list(dag.get("edges", []))
        layers = list(dag.get("layers", []))
        failure_policy: FailurePolicy = dag.get("failure_policy", "fail_fast")
        total_nodes = max(1, len(nodes_by_key))
        sem = asyncio.Semaphore(self._max_concurrency)

        for layer in layers:
            # Check cooperative cancellation / pause before dispatching each layer
            async with self._session_factory() as session:
                task = await self._manager.get_task(session, tenant_id=tenant_id, task_id=task_id)
                if task.status == "cancelling":
                    task = await self._manager.transition_task(
                        session, tenant_id=tenant_id, task_id=task_id, next_status="cancelled", reason="DAG workflow cancelled cooperatively."
                    )
                    await self._events.append_event(
                        session,
                        tenant_id=tenant_id,
                        task_id=task_id,
                        session_id=task.agent_session_id,
                        actor="dag-executor",
                        action="workflow.cancelled",
                        message="DAG workflow cancelled between layers.",
                    )
                    await session.commit()
                    return task
                if task.status in {"paused", "cancelled", "completed", "failed"}:
                    return task

                try:
                    budget_status = await enforce_execution_budget(
                        session,
                        tenant_id=tenant_id,
                        task=task,
                        budget=effective_budget,
                        elapsed_sec=time.monotonic() - started_monotonic,
                        is_workflow=True,
                    )
                except BudgetExhaustedError as exc:
                    cp = dict(task.checkpoint or {})
                    cp["budget_status"] = {"status": "exhausted", "reason": exc.reason, "message": str(exc)}
                    task.checkpoint = cp
                    task.summary = f"Budget exhausted ({exc.reason}): {exc}"
                    task = await self._manager.transition_task(
                        session, tenant_id=tenant_id, task_id=task_id, next_status="failed", reason=task.summary
                    )
                    await self._events.append_event(
                        session,
                        tenant_id=tenant_id,
                        task_id=task_id,
                        session_id=task.agent_session_id,
                        actor="dag-executor",
                        action="workflow.budget_exhausted",
                        level="error",
                        message=task.summary,
                        payload={"reason": exc.reason, "trace_id": trace_id},
                    )
                    await session.commit()
                    runtime_metrics.observe_dag_execution("budget_exhausted", time.monotonic() - started_monotonic)
                    runtime_metrics.inc_task("budget_exhausted")
                    return task

                cp = dict(task.checkpoint or {})
                cp["budget_status"] = budget_status
                task.checkpoint = cp
                dag_state = dict(cp.get("dag") or {})
                node_states = {k: dict(v) for k, v in (dag_state.get("node_states") or {}).items()}

            runnable = [k for k in layer if node_states.get(k, {}).get("status") == "pending"]
            if not runnable:
                continue

            # Mark runnable nodes running in DB before concurrent execution
            async with self._session_factory() as session:
                task = await self._manager.get_task(session, tenant_id=tenant_id, task_id=task_id)
                cp = dict(task.checkpoint or {})
                dag_state = dict(cp.get("dag") or {})
                node_states = {k: dict(v) for k, v in (dag_state.get("node_states") or {}).items()}
                for key in runnable:
                    st = node_states[key]
                    st["status"] = "running"
                    st["started_at"] = _utc_iso()
                    st["attempts"] = int(st.get("attempts", 0)) + 1
                    await self._events.append_event(
                        session,
                        tenant_id=tenant_id,
                        task_id=task_id,
                        session_id=task.agent_session_id,
                        actor="dag-executor",
                        action="workflow.node_started",
                        message=f"Node '{key}' started.",
                        payload={"node_key": key},
                    )
                dag_state["node_states"] = node_states
                cp["dag"] = dag_state
                task.checkpoint = cp
                await session.commit()

            async def _run_one(node_key: str) -> tuple[str, bool, dict[str, Any] | None, str | None]:
                async with sem:
                    node = nodes_by_key[node_key]
                    upstream = {
                        u: node_states[u].get("output")
                        for u in _upstream_nodes(node_key, edges)
                        if u in node_states and node_states[u].get("status") == "completed"
                    }
                    try:
                        out = await self._handler(node, upstream)
                        return node_key, True, out, None
                    except Exception as exc:
                        return node_key, False, None, f"{type(exc).__name__}: {exc}"[:400]

            results = await asyncio.gather(*(_run_one(k) for k in runnable))

            # Persist layer outcomes atomically
            stop_fail_fast = False
            async with self._session_factory() as session:
                task = await self._manager.get_task(session, tenant_id=tenant_id, task_id=task_id)
                cp = dict(task.checkpoint or {})
                dag_state = dict(cp.get("dag") or {})
                node_states = {k: dict(v) for k, v in (dag_state.get("node_states") or {}).items()}

                for node_key, ok, out, err in results:
                    st = node_states[node_key]
                    st["completed_at"] = _utc_iso()
                    if ok:
                        st["status"] = "completed"
                        st["output"] = out
                        st["error"] = None
                        await self._events.append_event(
                            session,
                            tenant_id=tenant_id,
                            task_id=task_id,
                            session_id=task.agent_session_id,
                            actor="dag-executor",
                            action="workflow.node_completed",
                            message=f"Node '{node_key}' completed.",
                            payload={"node_key": node_key},
                        )
                    else:
                        st["status"] = "failed"
                        st["error"] = err
                        await self._events.append_event(
                            session,
                            tenant_id=tenant_id,
                            task_id=task_id,
                            session_id=task.agent_session_id,
                            actor="dag-executor",
                            action="workflow.node_failed",
                            level="error",
                            message=f"Node '{node_key}' failed: {err}",
                            payload={"node_key": node_key, "error": err},
                        )
                        for ds in sorted(_downstream_nodes(node_key, edges)):
                            if node_states.get(ds, {}).get("status") == "pending":
                                node_states[ds]["status"] = "skipped"
                                node_states[ds]["error"] = f"Skipped due to failed upstream node '{node_key}'."
                                await self._events.append_event(
                                    session,
                                    tenant_id=tenant_id,
                                    task_id=task_id,
                                    session_id=task.agent_session_id,
                                    actor="dag-executor",
                                    action="workflow.node_skipped",
                                    message=f"Node '{ds}' skipped after '{node_key}' failed.",
                                    payload={"node_key": ds, "failed_upstream": node_key},
                                )
                        if failure_policy == "fail_fast":
                            stop_fail_fast = True

                if stop_fail_fast:
                    for key, st in node_states.items():
                        if st.get("status") == "pending":
                            st["status"] = "skipped"
                            st["error"] = "Skipped due to fail_fast policy."

                completed_n = sum(1 for s in node_states.values() if s.get("status") == "completed")
                failed_n = sum(1 for s in node_states.values() if s.get("status") == "failed")
                skipped_n = sum(1 for s in node_states.values() if s.get("status") == "skipped")
                dag_state["node_states"] = node_states
                dag_state["completed_count"] = completed_n
                dag_state["failed_count"] = failed_n
                dag_state["skipped_count"] = skipped_n
                cp["dag"] = dag_state
                task.checkpoint = cp
                task.progress = int(((completed_n + failed_n + skipped_n) / total_nodes) * 100)
                await session.commit()

            if stop_fail_fast:
                break

        # Finalize task status honestly based on actual node outcomes
        async with self._session_factory() as session:
            task = await self._manager.get_task(session, tenant_id=tenant_id, task_id=task_id)
            dag_state = (task.checkpoint or {}).get("dag") or {}
            node_states = dag_state.get("node_states") or {}
            failed_n = sum(1 for s in node_states.values() if s.get("status") == "failed")
            completed_n = sum(1 for s in node_states.values() if s.get("status") == "completed")
            skipped_n = sum(1 for s in node_states.values() if s.get("status") == "skipped")

            if task.status in {"paused", "cancelled", "completed", "failed"}:
                return task

            if failed_n > 0:
                task.summary = f"DAG workflow failed: {completed_n} completed, {failed_n} failed, {skipped_n} skipped."
                task = await self._manager.transition_task(
                    session, tenant_id=tenant_id, task_id=task_id, next_status="failed", reason=task.summary
                )
                await self._events.append_event(
                    session,
                    tenant_id=tenant_id,
                    task_id=task_id,
                    session_id=task.agent_session_id,
                    actor="dag-executor",
                    action="workflow.failed",
                    level="error",
                    message=task.summary,
                    payload={"completed": completed_n, "failed": failed_n, "skipped": skipped_n},
                )
                runtime_metrics.observe_dag_execution("failed", time.monotonic() - started_monotonic)
                runtime_metrics.inc_task("failed")
            else:
                task.progress = 100
                task.summary = f"DAG workflow completed: {completed_n} node(s) succeeded."
                task = await self._manager.transition_task(
                    session, tenant_id=tenant_id, task_id=task_id, next_status="completed", reason=task.summary
                )
                await self._events.append_event(
                    session,
                    tenant_id=tenant_id,
                    task_id=task_id,
                    session_id=task.agent_session_id,
                    actor="dag-executor",
                    action="workflow.completed",
                    message=task.summary,
                    payload={"completed": completed_n, "failed": 0, "skipped": skipped_n},
                )
                runtime_metrics.observe_dag_execution("completed", time.monotonic() - started_monotonic)
                runtime_metrics.inc_task("completed")
            await session.commit()
            return task
