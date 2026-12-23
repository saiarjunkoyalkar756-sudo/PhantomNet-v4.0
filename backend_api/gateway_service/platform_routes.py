"""Tenant-scoped REST API for the generic AI Agent Platform.

Reuses existing authentication/RBAC (`require_capability`), async DB session
management (`get_db`), standard response envelope (`success_response`), and
the append-only `ExecutionEventRepository`. Zero SOC execution logic.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.core.response import success_response
from backend_api.iam_service.policy import require_capability
from backend_api.shared.database import (
    AgentSessionRow,
    AgentStateRow,
    ExecutionEventRow,
    GraphEdgeRow,
    GraphNodeRow,
    MemoryRecordRow,
    TaskSessionRow,
    TaskStepRow,
    User,
    get_db,
)
from backend_api.shared.execution_event_repository import ExecutionEventRepository


router = APIRouter(prefix="/api/platform", tags=["Agent Platform"])
_event_repo = ExecutionEventRepository()

SessionStatus = Literal["active", "paused", "completed", "failed"]
TaskStatus = Literal["pending", "running", "paused", "awaiting_approval", "completed", "failed"]
TaskPriority = Literal["low", "medium", "high"]
MemoryType = Literal["semantic", "episodic", "procedural"]
EventLevel = Literal["info", "warn", "error"]
WORKFLOW_SCOPE = "workflow"


# ---------------------------------------------------------------------------
# Strict Request Schemas (extra="forbid" — clients cannot supply tenant_id)
# ---------------------------------------------------------------------------


class AgentSessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=512)
    agent_key: str = Field(default="planner", min_length=1, max_length=128)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AgentSessionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=512)
    status: SessionStatus | None = None


class TaskStepInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=512)
    status: TaskStatus = "pending"
    note: str = Field(default="", max_length=2000)


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=512)
    priority: TaskPriority = "medium"
    agent_key: str = Field(default="planner", min_length=1, max_length=128)
    agent_session_id: UUID | None = None
    summary: str = Field(default="", max_length=4000)
    steps: list[TaskStepInput] = Field(default_factory=list, max_length=50)


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TaskStatus | None = None
    progress: int | None = Field(default=None, ge=0, le=100)
    summary: str | None = Field(default=None, max_length=4000)
    checkpoint: dict[str, Any] | None = None


class AgentStateUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state_value: dict[str, Any] = Field(default_factory=dict)


class MemoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    memory_type: MemoryType = "semantic"
    title: str = Field(min_length=1, max_length=512)
    content: str = Field(min_length=1, max_length=16000)
    source_session_id: UUID | None = None
    tags: list[str] = Field(default_factory=list, max_length=20)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class MemoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=512)
    content: str | None = Field(default=None, min_length=1, max_length=16000)
    memory_type: MemoryType | None = None
    tags: list[str] | None = Field(default=None, max_length=20)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class ExecutionEventCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor: str = Field(min_length=1, max_length=128)
    action: str = Field(min_length=1, max_length=128)
    message: str = Field(default="", max_length=4000)
    level: EventLevel = "info"
    session_id: UUID | None = None
    task_id: UUID | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class WorkflowNodePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_key: str = Field(min_length=1, max_length=256)
    node_type: str = Field(default="subtask", min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=512)
    position_x: float = 0.0
    position_y: float = 0.0
    attributes: dict[str, Any] = Field(default_factory=dict)


class WorkflowEdgePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_node_key: str = Field(min_length=1, max_length=256)
    target_node_key: str = Field(min_length=1, max_length=256)
    relation: str = Field(default="depends_on", min_length=1, max_length=128)
    weight: float = Field(default=1.0, ge=0.0)


class WorkflowGraphSave(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nodes: list[WorkflowNodePayload] = Field(default_factory=list, max_length=250)
    edges: list[WorkflowEdgePayload] = Field(default_factory=list, max_length=500)


# ---------------------------------------------------------------------------
# Serializers
# ---------------------------------------------------------------------------


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt is not None else None


def _tenant_uuid(user: User) -> UUID:
    return UUID(str(user.tenant_id))


def _serialize_session(row: AgentSessionRow) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "title": row.title,
        "agent_key": row.agent_key,
        "status": row.status,
        "metadata": dict(row.metadata_json or {}),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def _serialize_step(row: TaskStepRow) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "task_id": str(row.task_id),
        "step_order": row.step_order,
        "title": row.title,
        "status": row.status,
        "duration_ms": row.duration_ms,
        "note": row.note,
        "output": dict(row.output or {}),
        "started_at": _iso(row.started_at),
        "completed_at": _iso(row.completed_at),
    }


def _serialize_task(row: TaskSessionRow, steps: list[TaskStepRow] | None = None) -> dict[str, Any]:
    data = {
        "id": str(row.id),
        "agent_session_id": str(row.agent_session_id) if row.agent_session_id else None,
        "title": row.title,
        "priority": row.priority,
        "status": row.status,
        "progress": row.progress,
        "agent_key": row.agent_key,
        "summary": row.summary,
        "checkpoint": dict(row.checkpoint or {}),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }
    if steps is not None:
        data["steps"] = [_serialize_step(s) for s in steps]
    return data


def _serialize_state(row: AgentStateRow) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "agent_session_id": str(row.agent_session_id),
        "state_key": row.state_key,
        "state_value": dict(row.state_value or {}),
        "version": row.version,
        "updated_at": _iso(row.updated_at),
    }


def _serialize_memory(row: MemoryRecordRow) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "source_session_id": str(row.source_session_id) if row.source_session_id else None,
        "memory_type": row.memory_type,
        "title": row.title,
        "content": row.content,
        "tags": list(row.tags or []),
        "confidence": row.confidence,
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def _serialize_event(row: ExecutionEventRow) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "session_id": str(row.session_id) if row.session_id else None,
        "task_id": str(row.task_id) if row.task_id else None,
        "level": row.level,
        "actor": row.actor,
        "action": row.action,
        "message": row.message,
        "payload": dict(row.payload or {}),
        "created_at": _iso(row.created_at),
    }


# ---------------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------------


@router.get("/overview")
async def get_platform_overview(
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    active_tasks = (
        await db.execute(
            select(func.count(TaskSessionRow.id)).where(
                TaskSessionRow.tenant_id == tid,
                TaskSessionRow.status.in_(["running", "awaiting_approval"]),
            )
        )
    ).scalar_one()
    completed_tasks = (
        await db.execute(
            select(func.count(TaskSessionRow.id)).where(
                TaskSessionRow.tenant_id == tid,
                TaskSessionRow.status == "completed",
            )
        )
    ).scalar_one()
    total_tasks = (
        await db.execute(select(func.count(TaskSessionRow.id)).where(TaskSessionRow.tenant_id == tid))
    ).scalar_one()
    total_sessions = (
        await db.execute(select(func.count(AgentSessionRow.id)).where(AgentSessionRow.tenant_id == tid))
    ).scalar_one()
    total_memory = (
        await db.execute(select(func.count(MemoryRecordRow.id)).where(MemoryRecordRow.tenant_id == tid))
    ).scalar_one()
    total_events = (
        await db.execute(select(func.count(ExecutionEventRow.id)).where(ExecutionEventRow.tenant_id == tid))
    ).scalar_one()
    return success_response(
        data={
            "active_tasks": int(active_tasks),
            "completed_tasks": int(completed_tasks),
            "total_tasks": int(total_tasks),
            "total_sessions": int(total_sessions),
            "total_memory_records": int(total_memory),
            "total_events": int(total_events),
        }
    )


# ---------------------------------------------------------------------------
# Agent Sessions
# ---------------------------------------------------------------------------


@router.post("/agent-sessions", status_code=status.HTTP_201_CREATED)
async def create_agent_session(
    body: AgentSessionCreate,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    row = AgentSessionRow(
        tenant_id=tid,
        user_id=getattr(current_user, "id", None),
        title=body.title.strip(),
        agent_key=body.agent_key.strip(),
        status="active",
        metadata_json=dict(body.metadata),
    )
    db.add(row)
    await db.flush()
    await _event_repo.append_event(
        db,
        tenant_id=tid,
        actor=str(getattr(current_user, "username", "operator")),
        action="session.created",
        message=f"Created agent session '{row.title}'.",
        session_id=row.id,
    )
    return success_response(data=_serialize_session(row))


@router.get("/agent-sessions")
async def list_agent_sessions(
    session_status: SessionStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    filters = [AgentSessionRow.tenant_id == tid]
    if session_status is not None:
        filters.append(AgentSessionRow.status == session_status)

    total = (await db.execute(select(func.count(AgentSessionRow.id)).where(*filters))).scalar_one()
    rows = (
        await db.execute(
            select(AgentSessionRow)
            .where(*filters)
            .order_by(AgentSessionRow.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    return success_response(
        data={"items": [_serialize_session(r) for r in rows], "total": int(total), "limit": limit, "offset": offset}
    )


@router.get("/agent-sessions/{session_id}")
async def get_agent_session(
    session_id: UUID,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    row = (
        await db.execute(
            select(AgentSessionRow).where(AgentSessionRow.id == session_id, AgentSessionRow.tenant_id == tid)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Agent session not found.")
    return success_response(data=_serialize_session(row))


@router.patch("/agent-sessions/{session_id}")
async def update_agent_session(
    session_id: UUID,
    body: AgentSessionUpdate,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    row = (
        await db.execute(
            select(AgentSessionRow).where(AgentSessionRow.id == session_id, AgentSessionRow.tenant_id == tid)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Agent session not found.")
    if body.title is not None:
        row.title = body.title.strip()
    if body.status is not None:
        row.status = body.status
    await db.flush()
    await _event_repo.append_event(
        db,
        tenant_id=tid,
        actor=str(getattr(current_user, "username", "operator")),
        action="session.updated",
        message=f"Updated agent session status to '{row.status}'.",
        session_id=row.id,
    )
    return success_response(data=_serialize_session(row))


# ---------------------------------------------------------------------------
# Task Sessions & Task Steps
# ---------------------------------------------------------------------------


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
async def create_task(
    body: TaskCreate,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    if body.agent_session_id is not None:
        parent = (
            await db.execute(
                select(AgentSessionRow.id).where(
                    AgentSessionRow.id == body.agent_session_id,
                    AgentSessionRow.tenant_id == tid,
                )
            )
        ).scalar_one_or_none()
        if parent is None:
            raise HTTPException(status_code=404, detail="Referenced agent session not found for tenant.")

    task = TaskSessionRow(
        tenant_id=tid,
        agent_session_id=body.agent_session_id,
        title=body.title.strip(),
        priority=body.priority,
        status="pending",
        progress=0,
        agent_key=body.agent_key.strip(),
        summary=body.summary.strip(),
        checkpoint={},
    )
    db.add(task)
    await db.flush()

    created_steps: list[TaskStepRow] = []
    for idx, step_in in enumerate(body.steps, start=1):
        step = TaskStepRow(
            tenant_id=tid,
            task_id=task.id,
            step_order=idx,
            title=step_in.title.strip(),
            status=step_in.status,
            note=step_in.note.strip(),
            output={},
        )
        db.add(step)
        created_steps.append(step)
    await db.flush()

    await _event_repo.append_event(
        db,
        tenant_id=tid,
        actor=str(getattr(current_user, "username", "operator")),
        action="task.created",
        message=f"Created task '{task.title}'.",
        session_id=task.agent_session_id,
        task_id=task.id,
    )
    return success_response(data=_serialize_task(task, created_steps))


@router.get("/tasks")
async def list_tasks(
    task_status: TaskStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    filters = [TaskSessionRow.tenant_id == tid]
    if task_status is not None:
        filters.append(TaskSessionRow.status == task_status)

    total = (await db.execute(select(func.count(TaskSessionRow.id)).where(*filters))).scalar_one()
    rows = (
        await db.execute(
            select(TaskSessionRow)
            .where(*filters)
            .order_by(TaskSessionRow.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    return success_response(
        data={"items": [_serialize_task(r) for r in rows], "total": int(total), "limit": limit, "offset": offset}
    )


@router.get("/tasks/{task_id}")
async def get_task(
    task_id: UUID,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    task = (
        await db.execute(select(TaskSessionRow).where(TaskSessionRow.id == task_id, TaskSessionRow.tenant_id == tid))
    ).scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    steps = (
        await db.execute(
            select(TaskStepRow)
            .where(TaskStepRow.task_id == task_id, TaskStepRow.tenant_id == tid)
            .order_by(TaskStepRow.step_order.asc())
        )
    ).scalars().all()
    return success_response(data=_serialize_task(task, list(steps)))


@router.patch("/tasks/{task_id}")
async def update_task(
    task_id: UUID,
    body: TaskUpdate,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    task = (
        await db.execute(select(TaskSessionRow).where(TaskSessionRow.id == task_id, TaskSessionRow.tenant_id == tid))
    ).scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    if body.status is not None:
        task.status = body.status
    if body.progress is not None:
        task.progress = body.progress
    if body.summary is not None:
        task.summary = body.summary.strip()
    if body.checkpoint is not None:
        task.checkpoint = dict(body.checkpoint)
    await db.flush()
    await _event_repo.append_event(
        db,
        tenant_id=tid,
        actor=str(getattr(current_user, "username", "operator")),
        action="task.updated",
        message=f"Updated task '{task.id}' (status={task.status}, progress={task.progress}%).",
        session_id=task.agent_session_id,
        task_id=task.id,
    )
    return success_response(data=_serialize_task(task))


@router.get("/tasks/{task_id}/steps")
async def list_task_steps(
    task_id: UUID,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    exists = (
        await db.execute(select(TaskSessionRow.id).where(TaskSessionRow.id == task_id, TaskSessionRow.tenant_id == tid))
    ).scalar_one_or_none()
    if exists is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    rows = (
        await db.execute(
            select(TaskStepRow)
            .where(TaskStepRow.task_id == task_id, TaskStepRow.tenant_id == tid)
            .order_by(TaskStepRow.step_order.asc())
        )
    ).scalars().all()
    return success_response(data={"items": [_serialize_step(s) for s in rows]})


@router.get("/tasks/{task_id}/steps/{step_id}")
async def get_task_step(
    task_id: UUID,
    step_id: UUID,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    row = (
        await db.execute(
            select(TaskStepRow).where(
                TaskStepRow.id == step_id,
                TaskStepRow.task_id == task_id,
                TaskStepRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Task step not found.")
    return success_response(data=_serialize_step(row))


# ---------------------------------------------------------------------------
# Agent States
# ---------------------------------------------------------------------------


@router.get("/agent-sessions/{session_id}/states")
async def list_agent_states(
    session_id: UUID,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    rows = (
        await db.execute(
            select(AgentStateRow).where(
                AgentStateRow.agent_session_id == session_id,
                AgentStateRow.tenant_id == tid,
            )
        )
    ).scalars().all()
    return success_response(data={"items": [_serialize_state(r) for r in rows]})


@router.get("/agent-sessions/{session_id}/states/{state_key}")
async def get_agent_state(
    session_id: UUID,
    state_key: str,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    row = (
        await db.execute(
            select(AgentStateRow).where(
                AgentStateRow.agent_session_id == session_id,
                AgentStateRow.state_key == state_key,
                AgentStateRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Agent state not found.")
    return success_response(data=_serialize_state(row))


@router.put("/agent-sessions/{session_id}/states/{state_key}")
async def upsert_agent_state(
    session_id: UUID,
    state_key: str,
    body: AgentStateUpsert,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    exists = (
        await db.execute(
            select(AgentSessionRow.id).where(
                AgentSessionRow.id == session_id,
                AgentSessionRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    if exists is None:
        raise HTTPException(status_code=404, detail="Agent session not found.")

    row = (
        await db.execute(
            select(AgentStateRow).where(
                AgentStateRow.agent_session_id == session_id,
                AgentStateRow.state_key == state_key,
                AgentStateRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = AgentStateRow(
            tenant_id=tid,
            agent_session_id=session_id,
            state_key=state_key,
            state_value=dict(body.state_value),
            version=1,
        )
        db.add(row)
    else:
        row.state_value = dict(body.state_value)
        row.version = int(row.version) + 1
    await db.flush()
    return success_response(data=_serialize_state(row))


# ---------------------------------------------------------------------------
# Memory Records
# ---------------------------------------------------------------------------


@router.post("/memory", status_code=status.HTTP_201_CREATED)
async def create_memory_record(
    body: MemoryCreate,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    if body.source_session_id is not None:
        src = (
            await db.execute(
                select(AgentSessionRow.id).where(
                    AgentSessionRow.id == body.source_session_id,
                    AgentSessionRow.tenant_id == tid,
                )
            )
        ).scalar_one_or_none()
        if src is None:
            raise HTTPException(status_code=404, detail="Referenced source session not found for tenant.")
    row = MemoryRecordRow(
        tenant_id=tid,
        source_session_id=body.source_session_id,
        memory_type=body.memory_type,
        title=body.title.strip(),
        content=body.content.strip(),
        tags=[t.strip() for t in body.tags if t.strip()],
        confidence=body.confidence,
    )
    db.add(row)
    await db.flush()
    await _event_repo.append_event(
        db,
        tenant_id=tid,
        actor=str(getattr(current_user, "username", "operator")),
        action="memory.created",
        message=f"Stored memory record '{row.title}'.",
        session_id=row.source_session_id,
    )
    return success_response(data=_serialize_memory(row))


@router.get("/memory")
async def list_memory_records(
    memory_type: MemoryType | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    filters = [MemoryRecordRow.tenant_id == tid]
    if memory_type is not None:
        filters.append(MemoryRecordRow.memory_type == memory_type)
    total = (await db.execute(select(func.count(MemoryRecordRow.id)).where(*filters))).scalar_one()
    rows = (
        await db.execute(
            select(MemoryRecordRow)
            .where(*filters)
            .order_by(MemoryRecordRow.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    return success_response(
        data={"items": [_serialize_memory(r) for r in rows], "total": int(total), "limit": limit, "offset": offset}
    )


@router.get("/memory/{record_id}")
async def get_memory_record(
    record_id: UUID,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    row = (
        await db.execute(select(MemoryRecordRow).where(MemoryRecordRow.id == record_id, MemoryRecordRow.tenant_id == tid))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Memory record not found.")
    return success_response(data=_serialize_memory(row))


@router.patch("/memory/{record_id}")
async def update_memory_record(
    record_id: UUID,
    body: MemoryUpdate,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    row = (
        await db.execute(select(MemoryRecordRow).where(MemoryRecordRow.id == record_id, MemoryRecordRow.tenant_id == tid))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Memory record not found.")
    if body.title is not None:
        row.title = body.title.strip()
    if body.content is not None:
        row.content = body.content.strip()
    if body.memory_type is not None:
        row.memory_type = body.memory_type
    if body.tags is not None:
        row.tags = [t.strip() for t in body.tags if t.strip()]
    if body.confidence is not None:
        row.confidence = body.confidence
    await db.flush()
    return success_response(data=_serialize_memory(row))


# ---------------------------------------------------------------------------
# Execution Events (append & list ONLY — never update or delete)
# ---------------------------------------------------------------------------


@router.post("/events", status_code=status.HTTP_201_CREATED)
async def append_execution_event(
    body: ExecutionEventCreate,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    row = await _event_repo.append_event(
        db,
        tenant_id=tid,
        actor=body.actor.strip(),
        action=body.action.strip(),
        message=body.message.strip(),
        level=body.level,
        session_id=body.session_id,
        task_id=body.task_id,
        payload=body.payload,
    )
    return success_response(data=_serialize_event(row))


@router.get("/events")
async def list_execution_events(
    task_id: UUID | None = Query(default=None),
    session_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    rows = await _event_repo.list_events(
        db,
        tenant_id=tid,
        task_id=task_id,
        session_id=session_id,
        limit=limit,
    )
    return success_response(data={"items": [_serialize_event(r) for r in rows], "limit": limit})


# ---------------------------------------------------------------------------
# Workflow Graph (tenant-scoped relational persistence)
# ---------------------------------------------------------------------------


@router.get("/workflows/graph")
async def get_workflow_graph(
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    nodes = (
        await db.execute(
            select(GraphNodeRow).where(
                GraphNodeRow.tenant_id == tid,
                GraphNodeRow.graph_scope == WORKFLOW_SCOPE,
            )
        )
    ).scalars().all()
    edges = (
        await db.execute(
            select(GraphEdgeRow).where(
                GraphEdgeRow.tenant_id == tid,
                GraphEdgeRow.graph_scope == WORKFLOW_SCOPE,
            )
        )
    ).scalars().all()
    key_by_id = {n.id: n.node_key for n in nodes}
    return success_response(
        data={
            "nodes": [
                {
                    "node_key": n.node_key,
                    "node_type": n.node_type,
                    "label": n.label,
                    "position_x": n.position_x or 0.0,
                    "position_y": n.position_y or 0.0,
                    "attributes": dict(n.attributes or {}),
                }
                for n in nodes
            ],
            "edges": [
                {
                    "source_node_key": key_by_id[e.source_node_id],
                    "target_node_key": key_by_id[e.target_node_id],
                    "relation": e.relation,
                    "weight": e.weight,
                }
                for e in edges
                if e.source_node_id in key_by_id and e.target_node_id in key_by_id
            ],
        }
    )


@router.put("/workflows/graph")
async def save_workflow_graph(
    body: WorkflowGraphSave,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    node_ids: dict[str, UUID] = {}
    for n in body.nodes:
        if n.node_key in node_ids:
            raise HTTPException(status_code=400, detail=f"Duplicate node_key '{n.node_key}'.")
        node_ids[n.node_key] = uuid4()

    for e in body.edges:
        if e.source_node_key not in node_ids or e.target_node_key not in node_ids:
            raise HTTPException(
                status_code=400,
                detail="Every workflow edge must reference nodes included in the tenant workflow payload.",
            )

    now = datetime.now(timezone.utc)
    await db.execute(
        delete(GraphEdgeRow).where(GraphEdgeRow.tenant_id == tid, GraphEdgeRow.graph_scope == WORKFLOW_SCOPE)
    )
    await db.execute(
        delete(GraphNodeRow).where(GraphNodeRow.tenant_id == tid, GraphNodeRow.graph_scope == WORKFLOW_SCOPE)
    )
    for n in body.nodes:
        db.add(
            GraphNodeRow(
                id=node_ids[n.node_key],
                tenant_id=tid,
                graph_scope=WORKFLOW_SCOPE,
                node_key=n.node_key,
                node_type=n.node_type,
                label=n.label,
                position_x=n.position_x,
                position_y=n.position_y,
                evidence_ids=[],
                attributes=dict(n.attributes),
                created_at=now,
                updated_at=now,
            )
        )
    await db.flush()
    for e in body.edges:
        db.add(
            GraphEdgeRow(
                id=uuid4(),
                tenant_id=tid,
                graph_scope=WORKFLOW_SCOPE,
                source_node_id=node_ids[e.source_node_key],
                target_node_id=node_ids[e.target_node_key],
                relation=e.relation,
                weight=e.weight,
                risk_score=0,
                evidence_ids=[],
                attributes={},
                created_at=now,
            )
        )
    await db.flush()
    await _event_repo.append_event(
        db,
        tenant_id=tid,
        actor=str(getattr(current_user, "username", "operator")),
        action="workflow.saved",
        message=f"Saved workflow graph ({len(body.nodes)} nodes, {len(body.edges)} edges).",
    )
    return success_response(data={"node_count": len(body.nodes), "edge_count": len(body.edges)})
