# DAG Workflow Executor (Phase I3)

> **Status:** Implemented in `backend_api/runtime/dag_executor.py` with zero database migrations.

## Capabilities
- **Strict validation (`validate_workflow_dag`)**: unique `node_key`, valid edge endpoints, no self-loops, no duplicate edges, supported node types (`trigger`, `start`, `task`, `subtask`, `agent`, `tool`, `condition`, `approval`, `summary`, `end`), and Kahn's topological sort cycle detection returning exact `cycle_nodes` and parallel execution `layers`.
- **Resumable execution (`DagWorkflowExecutor`)**: stores the DAG snapshot and per-node states in `TaskSessionRow.checkpoint["dag"]`. Resuming skips already-`completed` nodes and passes their persisted outputs to downstream nodes.
- **Bounded parallel fan-out**: executes ready nodes within each topological layer concurrently via `asyncio.Semaphore(max_concurrency)`.
- **Failure policies**:
  - `fail_fast` (default): skips remaining downstream and pending nodes after the first failure and marks the task `failed`.
  - `continue_on_error`: skips only downstream dependents of failed nodes while allowing independent branches to complete; still marks the task `failed` honestly if any node failed.
- **Cooperative cancellation**: checks `task.status == "cancelling"` before each layer and transitions cleanly to `cancelled`.
- **Append-only audit trail**: emits `workflow.queued`, `workflow.started`, `workflow.node_started`, `workflow.node_completed`, `workflow.node_failed`, `workflow.node_skipped`, `workflow.completed`, `workflow.failed`, and `workflow.cancelled` via `ExecutionEventRepository`.
- **Engine integration**: `AutonomousEngine.run_task` detects `checkpoint["dag"]` and dispatches automatically, so both `BackgroundExecutionManager` and `durable_worker.py` execute DAG workflows seamlessly.
- **API routes** (tenant-scoped, RBAC-enforced):
  - `POST /api/platform/workflows/validate`
  - `POST /api/platform/workflows/execute`

## Limitations
- Built-in node handlers run in **deterministic simulation mode** (safe productivity placeholder outputs; no shell execution, live network enforcement, or arbitrary code evaluation).
- Node-level retries and conditional edge expressions (`if/else` branching) are not yet implemented.
- Cancellation is checked between topological layers (in-flight nodes in the current layer finish cleanly before stopping).
