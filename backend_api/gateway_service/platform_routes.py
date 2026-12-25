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
    AgentDefinitionRow,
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
    agent_id: UUID | None = None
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

    checkpoint_data: dict[str, Any] = {}
    effective_agent_key = body.agent_key.strip()
    if body.agent_id is not None:
        agent_row = (
            await db.execute(
                select(AgentDefinitionRow).where(
                    AgentDefinitionRow.id == body.agent_id,
                    AgentDefinitionRow.tenant_id == tid,
                )
            )
        ).scalar_one_or_none()
        if agent_row is None:
            raise HTTPException(status_code=404, detail="Referenced agent not found for tenant.")
        if agent_row.status == "archived":
            raise HTTPException(status_code=409, detail="Archived agents cannot be assigned to new tasks.")
        effective_agent_key = agent_row.name
        checkpoint_data = {
            "agent_snapshot": {
                "agent_id": str(agent_row.id),
                "version_number": agent_row.current_version,
                "name": agent_row.name,
                "system_instructions": agent_row.system_instructions,
                "model_provider": agent_row.model_provider,
                "model_name": agent_row.model_name,
                "configuration": dict(agent_row.configuration or {}),
            }
        }

    task = TaskSessionRow(
        tenant_id=tid,
        agent_session_id=body.agent_session_id,
        title=body.title.strip(),
        priority=body.priority,
        status="pending",
        progress=0,
        agent_key=effective_agent_key,
        summary=body.summary.strip(),
        checkpoint=checkpoint_data,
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


@router.get("/memory/search")
async def search_memory(
    q: str = Query(default="", max_length=256),
    memory_type: MemoryType | None = Query(default=None),
    scope_tag: str | None = Query(default=None, max_length=64),
    max_age_days: int | None = Query(default=None, ge=1, le=3650),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """Keyword & tag relevance search across tenant memory (not vector/semantic search)."""
    items = await search_memory_records(
        db,
        tenant_id=_tenant_uuid(current_user),
        query=q,
        memory_type=memory_type,
        scope_tag=scope_tag,
        max_age_days=max_age_days,
        limit=limit,
    )
    return success_response(data={"items": items, "match_mode": "keyword_and_tag"})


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


@router.delete("/memory/{record_id}")
async def delete_memory_record(
    record_id: UUID,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Delete a tenant-owned memory record with strict tenant isolation."""
    tid = _tenant_uuid(current_user)
    row = (
        await db.execute(
            select(MemoryRecordRow).where(
                MemoryRecordRow.id == record_id,
                MemoryRecordRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Memory record not found.")
    title = row.title
    await db.delete(row)
    await db.flush()
    await _event_repo.append_event(
        db,
        tenant_id=tid,
        actor=str(getattr(current_user, "username", "operator")),
        action="memory.deleted",
        message=f"Deleted memory record '{title}'.",
        payload={"record_id": str(record_id)},
    )
    return success_response(data={"id": str(record_id), "deleted": True})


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


class WorkflowExecuteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="Workflow DAG Run", min_length=1, max_length=256)
    agent_session_id: UUID | None = None
    failure_policy: Literal["fail_fast", "continue_on_error"] = "fail_fast"
    run_immediately: bool = False
    nodes: list[WorkflowNodePayload] | None = Field(default=None, max_length=250)
    edges: list[WorkflowEdgePayload] | None = Field(default=None, max_length=500)


async def _load_tenant_workflow_dicts(
    db: AsyncSession, tid: UUID
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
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
    node_dicts = [
        {
            "node_key": n.node_key,
            "node_type": n.node_type,
            "label": n.label,
            "attributes": dict(n.attributes or {}),
        }
        for n in nodes
    ]
    edge_dicts = [
        {
            "source_node_key": key_by_id[e.source_node_id],
            "target_node_key": key_by_id[e.target_node_id],
            "relation": e.relation,
            "weight": e.weight,
        }
        for e in edges
        if e.source_node_id in key_by_id and e.target_node_id in key_by_id
    ]
    return node_dicts, edge_dicts


@router.post("/workflows/validate")
async def validate_workflow_dag_route(
    body: WorkflowGraphSave | None = None,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.dag_executor import validate_workflow_dag

    tid = _tenant_uuid(current_user)
    if body is not None:
        node_dicts = [n.model_dump() for n in body.nodes]
        edge_dicts = [e.model_dump() for e in body.edges]
    else:
        node_dicts, edge_dicts = await _load_tenant_workflow_dicts(db, tid)
    result = validate_workflow_dag(node_dicts, edge_dicts)
    return success_response(data=result.to_dict())


@router.post("/workflows/execute", status_code=status.HTTP_202_ACCEPTED)
async def execute_workflow_dag_route(
    body: WorkflowExecuteRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.dag_executor import WorkflowValidationError, build_dag_snapshot

    tid = _tenant_uuid(current_user)
    if body.nodes is not None:
        node_dicts = [n.model_dump() for n in body.nodes]
        edge_dicts = [e.model_dump() for e in (body.edges or [])]
    else:
        node_dicts, edge_dicts = await _load_tenant_workflow_dicts(db, tid)

    try:
        dag_snapshot = build_dag_snapshot(
            node_dicts,
            edge_dicts,
            failure_policy=body.failure_policy,
        )
    except WorkflowValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": str(exc), "errors": exc.errors, "cycle_nodes": exc.cycle_nodes},
        ) from exc

    if body.agent_session_id is not None:
        sess = (
            await db.execute(
                select(AgentSessionRow).where(
                    AgentSessionRow.tenant_id == tid,
                    AgentSessionRow.id == body.agent_session_id,
                )
            )
        ).scalar_one_or_none()
        if sess is None:
            raise HTTPException(status_code=404, detail="Agent session not found in tenant.")

    now = datetime.now(timezone.utc)
    task = TaskSessionRow(
        id=uuid4(),
        tenant_id=tid,
        agent_session_id=body.agent_session_id,
        title=body.title,
        priority="medium",
        status="queued",
        progress=0,
        agent_key="dag-executor",
        summary=f"Queued DAG workflow ({len(dag_snapshot['nodes'])} nodes, {len(dag_snapshot['layers'])} layers).",
        checkpoint={"dag": dag_snapshot},
        created_at=now,
        updated_at=now,
    )
    db.add(task)
    await db.flush()
    await _event_repo.append_event(
        db,
        tenant_id=tid,
        task_id=task.id,
        session_id=body.agent_session_id,
        actor=str(getattr(current_user, "username", "operator")),
        action="workflow.queued",
        message=task.summary,
        payload={
            "node_count": len(dag_snapshot["nodes"]),
            "edge_count": len(dag_snapshot["edges"]),
            "layers": dag_snapshot["layers"],
            "failure_policy": body.failure_policy,
        },
    )
    await db.commit()
    await db.refresh(task)

    started_bg = False
    if body.run_immediately:
        _task_row, started_bg = await _bg_manager.start_background(
            tenant_id=tid,
            task_id=task.id,
        )

    return success_response(
        data={
            "task": _serialize_task(task),
            "started_background": started_bg,
            "layers": dag_snapshot["layers"],
            "failure_policy": body.failure_policy,
        }
    )


# ---------------------------------------------------------------------------
# Phase 1: Persistent Lifecycle Controls, Checkpoints & SSE Event Stream
# ---------------------------------------------------------------------------

import asyncio
import json

from fastapi import Header
from fastapi.responses import StreamingResponse

from backend_api.runtime.lifecycle import InvalidLifecycleTransitionError
from backend_api.runtime.manager import PlatformManager
from backend_api.shared.database import TaskCheckpointRow

_manager = PlatformManager(event_repo=_event_repo)


async def _run_lifecycle_action(
    *,
    task_id: UUID,
    next_status: str,
    reason: str,
    current_user: User,
    db: AsyncSession,
):
    tid = _tenant_uuid(current_user)
    actor = str(getattr(current_user, "username", "operator"))
    try:
        task = await _manager.transition_task(
            db,
            tenant_id=tid,
            task_id=task_id,
            next_status=next_status,
            actor=actor,
            reason=reason,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidLifecycleTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return success_response(data=_serialize_task(task))


@router.post("/tasks/{task_id}/start")
async def start_task(
    task_id: UUID,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    return await _run_lifecycle_action(
        task_id=task_id, next_status="queued", reason="Task queued for autonomous execution.", current_user=current_user, db=db
    )


@router.post("/tasks/{task_id}/pause")
async def pause_task(
    task_id: UUID,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    return await _run_lifecycle_action(
        task_id=task_id, next_status="paused", reason="Task paused by operator.", current_user=current_user, db=db
    )


@router.post("/tasks/{task_id}/resume")
async def resume_task(
    task_id: UUID,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    return await _run_lifecycle_action(
        task_id=task_id, next_status="running", reason="Task resumed by operator.", current_user=current_user, db=db
    )


@router.post("/tasks/{task_id}/cancel")
async def cancel_task(
    task_id: UUID,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    return await _run_lifecycle_action(
        task_id=task_id, next_status="cancelling", reason="Cancellation requested by operator.", current_user=current_user, db=db
    )


@router.post("/tasks/{task_id}/retry")
async def retry_task(
    task_id: UUID,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    return await _run_lifecycle_action(
        task_id=task_id, next_status="queued", reason="Task requeued for retry by operator.", current_user=current_user, db=db
    )


@router.get("/tasks/{task_id}/checkpoints")
async def list_task_checkpoints(
    task_id: UUID,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    try:
        await _manager.get_task(db, tenant_id=tid, task_id=task_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    rows = (
        await db.execute(
            select(TaskCheckpointRow)
            .where(TaskCheckpointRow.task_id == task_id, TaskCheckpointRow.tenant_id == tid)
            .order_by(TaskCheckpointRow.sequence_no.asc())
        )
    ).scalars().all()
    return success_response(
        data={
            "items": [
                {
                    "id": str(r.id),
                    "sequence_no": r.sequence_no,
                    "task_status": r.task_status,
                    "state_snapshot": dict(r.state_snapshot or {}),
                    "created_at": _iso(r.created_at),
                }
                for r in rows
            ]
        }
    )


@router.get("/tasks/{task_id}/events/stream")
async def stream_task_events(
    task_id: UUID,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    max_events: int = Query(default=100, ge=1, le=200),
    follow: bool = Query(default=False),
    max_wait_sec: float = Query(default=15.0, ge=0.5, le=60.0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """Tenant-safe Server-Sent Events (SSE) stream with Last-Event-ID replay, live tailing, and heartbeats."""
    tid = _tenant_uuid(current_user)
    try:
        await _manager.get_task(db, tenant_id=tid, task_id=task_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    async def _fetch_events(session: AsyncSession) -> list[ExecutionEventRow]:
        return list(
            (
                await session.execute(
                    select(ExecutionEventRow)
                    .where(ExecutionEventRow.tenant_id == tid, ExecutionEventRow.task_id == task_id)
                    .order_by(ExecutionEventRow.created_at.asc())
                    .limit(max_events)
                )
            ).scalars().all()
        )

    initial_rows = await _fetch_events(db)
    seen_last = last_event_id is None
    replay_items = []
    seen_ids: set[str] = set()
    for row in initial_rows:
        rid = str(row.id)
        if not seen_last:
            seen_ids.add(rid)
            if rid == last_event_id:
                seen_last = True
            continue
        seen_ids.add(rid)
        replay_items.append(_serialize_event(row))

    async def event_generator():
        for item in replay_items:
            yield f"id: {item['id']}\nevent: {item['action']}\ndata: {json.dumps(item)}\n\n"
            await asyncio.sleep(0)
        yield f": heartbeat {datetime.now(timezone.utc).isoformat()}\n\n"

        if not follow:
            return

        loop = asyncio.get_running_loop()
        deadline = loop.time() + max_wait_sec
        while loop.time() < deadline:
            await asyncio.sleep(0.5)
            async with AsyncSessionLocal() as tail_db:
                rows = await _fetch_events(tail_db)
                for row in rows:
                    rid = str(row.id)
                    if rid in seen_ids:
                        continue
                    seen_ids.add(rid)
                    item = _serialize_event(row)
                    yield f"id: {item['id']}\nevent: {item['action']}\ndata: {json.dumps(item)}\n\n"
                task_row = await _manager.get_task(tail_db, tenant_id=tid, task_id=task_id)
                if task_row.status in {"completed", "failed", "cancelled"}:
                    yield f": done {task_row.status}\n\n"
                    return
            yield f": heartbeat {datetime.now(timezone.utc).isoformat()}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------------------------------------------------------------------------
# Phase 2: Autonomous Planner / Worker Execution & Dual Graph Inspection
# ---------------------------------------------------------------------------

from backend_api.runtime.engine import AutonomousEngine
from backend_api.runtime.graph_sync import CONTEXT_SCOPE, EXECUTION_SCOPE
from backend_api.runtime.worker import WorkerPool
from backend_api.shared.database import AgentIntentRow, AsyncSessionLocal, GraphAnchorRow


@router.get("/tasks/{task_id}/intents")
async def list_task_intents(
    task_id: UUID,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    try:
        await _manager.get_task(db, tenant_id=tid, task_id=task_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    rows = (
        await db.execute(
            select(AgentIntentRow)
            .where(AgentIntentRow.tenant_id == tid, AgentIntentRow.task_id == task_id)
            .order_by(AgentIntentRow.priority.asc(), AgentIntentRow.created_at.asc())
        )
    ).scalars().all()
    return success_response(
        data={
            "items": [
                {
                    "id": str(r.id),
                    "idempotency_key": r.idempotency_key,
                    "intent_type": r.intent_type,
                    "title": r.title,
                    "status": r.status,
                    "priority": r.priority,
                    "depends_on": list(r.depends_on_json or []),
                    "attempts": r.attempts,
                    "max_attempts": r.max_attempts,
                    "output_payload": dict(r.output_payload or {}),
                    "last_error": r.last_error,
                }
                for r in rows
            ]
        }
    )


from backend_api.runtime.scheduler import BackgroundExecutionManager

_bg_manager = BackgroundExecutionManager(AsyncSessionLocal, manager=_manager)


@router.post("/tasks/{task_id}/run", status_code=status.HTTP_202_ACCEPTED)
async def execute_task_autonomously(
    task_id: UUID,
    concurrency: int = Query(default=2, ge=1, le=8),
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Enqueue and launch a tracked background autonomous runner; returns promptly with persisted status."""
    tid = _tenant_uuid(current_user)
    try:
        await _manager.get_task(db, tenant_id=tid, task_id=task_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await db.commit()

    task, started_new = await _bg_manager.start_background(
        tenant_id=tid,
        task_id=task_id,
        concurrency=concurrency,
    )
    return success_response(
        data={
            **_serialize_task(task),
            "background_started": started_new,
            "already_running": not started_new,
        }
    )


@router.get("/graphs/dual")
async def get_dual_graphs(
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """Return separate Context Graph, Execution Graph, and provenance GraphAnchors for the tenant."""
    tid = _tenant_uuid(current_user)
    all_nodes = (
        await db.execute(
            select(GraphNodeRow).where(
                GraphNodeRow.tenant_id == tid,
                GraphNodeRow.graph_scope.in_([CONTEXT_SCOPE, EXECUTION_SCOPE]),
            )
        )
    ).scalars().all()
    all_edges = (
        await db.execute(
            select(GraphEdgeRow).where(
                GraphEdgeRow.tenant_id == tid,
                GraphEdgeRow.graph_scope.in_([CONTEXT_SCOPE, EXECUTION_SCOPE]),
            )
        )
    ).scalars().all()
    anchors = (
        await db.execute(select(GraphAnchorRow).where(GraphAnchorRow.tenant_id == tid))
    ).scalars().all()

    key_by_id = {n.id: n.node_key for n in all_nodes}

    def _pack(scope: str):
        nodes = [
            {"id": n.node_key, "type": n.node_type, "label": n.label, "attributes": dict(n.attributes or {})}
            for n in all_nodes
            if n.graph_scope == scope
        ]
        edges = [
            {
                "source": key_by_id[e.source_node_id],
                "target": key_by_id[e.target_node_id],
                "relation": e.relation,
            }
            for e in all_edges
            if e.graph_scope == scope and e.source_node_id in key_by_id and e.target_node_id in key_by_id
        ]
        return {"nodes": nodes, "edges": edges}

    return success_response(
        data={
            "context_graph": _pack(CONTEXT_SCOPE),
            "execution_graph": _pack(EXECUTION_SCOPE),
            "anchors": [
                {
                    "id": str(a.id),
                    "execution_node_key": key_by_id.get(a.execution_node_id),
                    "context_node_key": key_by_id.get(a.context_node_id),
                    "anchor_type": a.anchor_type,
                    "provenance_note": a.provenance_note,
                }
                for a in anchors
            ],
        }
    )


# ---------------------------------------------------------------------------
# Phase 3: Memory Search, Usage Tracking, Tool Registry & Human Interactions
# ---------------------------------------------------------------------------

from backend_api.iam_service.policy import ROLE_CAPABILITIES
from backend_api.runtime.interactions import HumanInteractionService, InteractionConflictError
from backend_api.runtime.memory_service import search_memory_records
from backend_api.runtime.tool_registry import ProductivityToolRegistry, ToolPermissionError
from backend_api.shared.database import HumanInteractionRow, ProviderUsageRow

_tool_registry = ProductivityToolRegistry()
_interaction_service = HumanInteractionService(manager=_manager, event_repo=_event_repo)


class ToolInvokePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input: dict[str, Any] = Field(default_factory=dict)
    task_id: UUID | None = None


class InteractionCreatePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=4000)
    interaction_type: Literal["clarification", "approval"] = "clarification"
    options: list[str] = Field(default_factory=list, max_length=10)


class InteractionRespondPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    response_text: str = Field(min_length=1, max_length=4000)


@router.get("/usage")
async def get_provider_usage(
    task_id: UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    filters = [ProviderUsageRow.tenant_id == tid]
    if task_id is not None:
        filters.append(ProviderUsageRow.task_id == task_id)
    rows = (
        await db.execute(
            select(ProviderUsageRow).where(*filters).order_by(ProviderUsageRow.created_at.desc()).limit(limit)
        )
    ).scalars().all()
    total_input = sum(r.input_tokens for r in rows)
    total_output = sum(r.output_tokens for r in rows)
    return success_response(
        data={
            "total_input_tokens": total_input,
            "total_output_tokens": total_output,
            "items": [
                {
                    "id": str(r.id),
                    "task_id": str(r.task_id) if r.task_id else None,
                    "provider": r.provider,
                    "model": r.model,
                    "role": r.role,
                    "input_tokens": r.input_tokens,
                    "output_tokens": r.output_tokens,
                    "latency_ms": r.latency_ms,
                    "status": r.status,
                    "error_message": r.error_message,
                    "created_at": _iso(r.created_at),
                }
                for r in rows
            ],
        }
    )


@router.get("/tools")
async def list_registered_tools(
    current_user: User = Depends(require_capability("alerts:read")),
):
    return success_response(data={"items": _tool_registry.list_tools()})


@router.post("/tools/{tool_id}/invoke")
async def invoke_registered_tool(
    tool_id: str,
    body: ToolInvokePayload,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    role = str(getattr(current_user, "role", "")).strip().lower()
    caps = ROLE_CAPABILITIES.get(role, frozenset())
    try:
        result = await _tool_registry.invoke(
            db,
            tenant_id=_tenant_uuid(current_user),
            tool_id=tool_id,
            raw_input=body.input,
            granted_capabilities=caps,
            task_id=body.task_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ToolPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(data=result)


@router.post("/tasks/{task_id}/interactions", status_code=status.HTTP_201_CREATED)
async def create_task_interaction(
    task_id: UUID,
    body: InteractionCreatePayload,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    try:
        row = await _interaction_service.request_input(
            db,
            tenant_id=_tenant_uuid(current_user),
            task_id=task_id,
            question=body.question,
            interaction_type=body.interaction_type,
            options=body.options,
            actor=str(getattr(current_user, "username", "operator")),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return success_response(
        data={
            "id": str(row.id),
            "task_id": str(row.task_id),
            "interaction_type": row.interaction_type,
            "question": row.question,
            "options": list(row.options_json or []),
            "status": row.status,
            "created_at": _iso(row.created_at),
        }
    )


@router.get("/tasks/{task_id}/interactions")
async def list_task_interactions(
    task_id: UUID,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    rows = (
        await db.execute(
            select(HumanInteractionRow)
            .where(HumanInteractionRow.tenant_id == tid, HumanInteractionRow.task_id == task_id)
            .order_by(HumanInteractionRow.created_at.desc())
        )
    ).scalars().all()
    return success_response(
        data={
            "items": [
                {
                    "id": str(r.id),
                    "task_id": str(r.task_id),
                    "interaction_type": r.interaction_type,
                    "question": r.question,
                    "options": list(r.options_json or []),
                    "response_text": r.response_text,
                    "status": r.status,
                    "responded_by": r.responded_by,
                    "created_at": _iso(r.created_at),
                    "responded_at": _iso(r.responded_at),
                }
                for r in rows
            ]
        }
    )


@router.post("/interactions/{interaction_id}/respond")
async def respond_task_interaction(
    interaction_id: UUID,
    body: InteractionRespondPayload,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    try:
        row = await _interaction_service.respond(
            db,
            tenant_id=_tenant_uuid(current_user),
            interaction_id=interaction_id,
            response_text=body.response_text,
            responded_by=str(getattr(current_user, "username", "operator")),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InteractionConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return success_response(
        data={
            "id": str(row.id),
            "task_id": str(row.task_id),
            "status": row.status,
            "response_text": row.response_text,
            "responded_by": row.responded_by,
            "responded_at": _iso(row.responded_at),
        }
    )


# ---------------------------------------------------------------------------
# Phase 4 + Dashboard Write-Only Provider API Key Management
# ---------------------------------------------------------------------------

import os
from backend_api.gateway_service.provider_config_store import (
    PROVIDER_BY_KEY,
    apply_stored_active_provider,
    delete_provider_config,
    get_public_provider_status,
    get_runtime_provider_config,
    is_valid_provider_key,
    save_provider_config,
)

# Apply any dashboard-saved active provider to process env when the router loads.
apply_stored_active_provider()


class ProviderConfigRequest(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    api_key: str | None = Field(default=None, max_length=512)
    model: str | None = Field(default=None, max_length=160)
    base_url: str | None = Field(default=None, max_length=512)
    set_active: bool = False
    enabled: bool = True
    priority: int = Field(default=100, ge=1, le=1000)


ProviderConfigRequest.model_rebuild()


@router.get("/providers/status")
async def get_providers_status(
    current_user: User = Depends(require_capability("alerts:read")),
):
    """Return non-secret configuration status of supported LLM providers."""
    return success_response(data=get_public_provider_status())


@router.put("/providers/{provider_key}")
async def upsert_provider_config(
    provider_key: str,
    payload: ProviderConfigRequest,
    current_user: User = Depends(require_capability("cases:write")),
):
    """Save or update an encrypted, write-only LLM provider API key from the dashboard."""
    key = provider_key.strip().lower()
    if not is_valid_provider_key(key):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported provider '{provider_key}'. Supported: {', '.join(sorted(PROVIDER_BY_KEY))} or custom_<name>",
        )
    if payload.base_url:
        u = payload.base_url.strip().lower()
        if not (u.startswith("https://") or u.startswith("http://")):
            raise HTTPException(
                status_code=400,
                detail="base_url must start with http:// or https://",
            )
    try:
        updated_by = getattr(current_user, "email", None) or getattr(current_user, "username", None) or str(getattr(current_user, "id", "operator"))
        data = save_provider_config(
            key,
            api_key=payload.api_key,
            model=payload.model,
            base_url=payload.base_url,
            name=payload.name,
            set_active=payload.set_active,
            enabled=payload.enabled,
            priority=payload.priority,
            updated_by=updated_by,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return success_response(data=data)


@router.delete("/providers/{provider_key}")
async def remove_provider_config(
    provider_key: str,
    current_user: User = Depends(require_capability("cases:write")),
):
    """Delete a dashboard-stored provider configuration (falls back to .env if present)."""
    key = provider_key.strip().lower()
    if not is_valid_provider_key(key):
        raise HTTPException(status_code=404, detail=f"Unknown provider '{provider_key}'.")
    return success_response(data=delete_provider_config(key))


@router.post("/providers/{provider_key}/test")
async def test_provider_connection(
    provider_key: str,
    current_user: User = Depends(require_capability("cases:write")),
):
    """Probe the configured provider with a tiny bounded call and return scrubbed diagnostics."""
    from backend_api.gateway_service.llm_client import LlmProviderClient, scrub_sensitive_text

    key = provider_key.strip().lower()
    if not is_valid_provider_key(key):
        raise HTTPException(status_code=404, detail=f"Unknown provider '{provider_key}'.")

    cfg = get_runtime_provider_config(key)
    runtime_provider = cfg.get("runtime_provider") or ("openai_compatible" if key.startswith("custom_") else key)
    client = LlmProviderClient(
        provider=runtime_provider,
        api_key=cfg.get("api_key") or None,
        model=cfg.get("model") or None,
        ollama_url=cfg.get("base_url") if runtime_provider == "ollama" else None,
        base_url=cfg.get("base_url") if runtime_provider != "ollama" else None,
        timeout=10.0,
    )
    res = client.complete_chat(
        system_prompt="Reply with the single word OK.",
        messages=[{"role": "user", "content": "ping"}],
        temperature=0.0,
        max_tokens=8,
    )
    return success_response(
        data={
            "provider_key": key,
            "ok": res.ok,
            "model": res.model,
            "latency_ms": res.latency_ms,
            "error_code": res.error_code,
            "error_message": scrub_sensitive_text(res.error_message) if res.error_message else None,
        }
    )


# ---------------------------------------------------------------------------
# Phase I4: Observability, Trace Timeline & Execution Budgets
# ---------------------------------------------------------------------------


@router.get("/metrics/runtime")
async def get_runtime_metrics(
    current_user: User = Depends(require_capability("alerts:read")),
):
    from backend_api.runtime.observability import runtime_metrics

    return success_response(data=runtime_metrics.snapshot())


@router.get("/tasks/{task_id}/timeline")
async def get_task_trace_timeline(
    task_id: UUID,
    trace_id: str | None = Query(default=None, max_length=128),
    limit: int = Query(default=200, ge=1, le=500),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    task = (
        await db.execute(
            select(TaskSessionRow).where(
                TaskSessionRow.tenant_id == tid,
                TaskSessionRow.id == task_id,
            )
        )
    ).scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found for tenant.")

    rows = (
        await db.execute(
            select(ExecutionEventRow)
            .where(
                ExecutionEventRow.tenant_id == tid,
                ExecutionEventRow.task_id == task_id,
            )
            .order_by(ExecutionEventRow.created_at.asc())
            .limit(limit)
        )
    ).scalars().all()

    items = [_serialize_event(r) for r in rows]
    if trace_id:
        items = [ev for ev in items if (ev.get("payload") or {}).get("trace_id") == trace_id]

    cp = dict(task.checkpoint or {})
    return success_response(
        data={
            "task_id": str(task.id),
            "trace_id": cp.get("trace_id"),
            "budget_status": cp.get("budget_status"),
            "items": items,
        }
    )


@router.get("/budgets/summary")
async def get_budget_summary(
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import func as _sql_func
    from backend_api.runtime.observability import ExecutionBudget
    from backend_api.shared.database import ProviderUsageRow

    tid = _tenant_uuid(current_user)
    budget = ExecutionBudget.from_env()
    tenant_tokens = (
        await db.execute(
            select(
                _sql_func.coalesce(
                    _sql_func.sum(ProviderUsageRow.input_tokens + ProviderUsageRow.output_tokens), 0
                )
            ).where(ProviderUsageRow.tenant_id == tid)
        )
    ).scalar_one()
    return success_response(
        data={
            "tenant_tokens_used": int(tenant_tokens),
            "limits": budget.to_dict(),
        }
    )


# ---------------------------------------------------------------------------
# Phase J: Memory Lifecycle (Deduplicate, Compact, TTL Cleanup)
# ---------------------------------------------------------------------------


class MemoryCompactRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=512)
    memory_ids: list[UUID] = Field(min_length=2, max_length=50)
    delete_sources: bool = False


class MemoryCleanupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_age_days: int = Field(ge=1, le=3650)
    dry_run: bool = True


@router.post("/memory/deduplicate")
async def deduplicate_memory_route(
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.memory_service import find_duplicate_memories

    tid = _tenant_uuid(current_user)
    groups = await find_duplicate_memories(db, tenant_id=tid)
    return success_response(data={"duplicate_groups": groups, "group_count": len(groups)})


@router.post("/memory/compact")
async def compact_memory_route(
    body: MemoryCompactRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.memory_service import compact_memories

    tid = _tenant_uuid(current_user)
    try:
        result = await compact_memories(
            db,
            tenant_id=tid,
            title=body.title,
            memory_ids=body.memory_ids,
            delete_sources=body.delete_sources,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await _event_repo.append_event(
        db,
        tenant_id=tid,
        actor=str(getattr(current_user, "username", "operator")),
        action="memory.compacted",
        message=f"Compacted {len(result['source_ids'])} memory records into '{body.title}'.",
        payload=result,
    )
    await db.commit()
    return success_response(data=result)


@router.post("/memory/cleanup")
async def cleanup_memory_route(
    body: MemoryCleanupRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.memory_service import cleanup_expired_memories

    tid = _tenant_uuid(current_user)
    result = await cleanup_expired_memories(
        db,
        tenant_id=tid,
        max_age_days=body.max_age_days,
        dry_run=body.dry_run,
    )
    if not body.dry_run and result["deleted_count"] > 0:
        await _event_repo.append_event(
            db,
            tenant_id=tid,
            actor=str(getattr(current_user, "username", "operator")),
            action="memory.cleanup",
            message=f"Purged {result['deleted_count']} expired memory record(s) older than {body.max_age_days} day(s).",
            payload={"max_age_days": body.max_age_days, "deleted_count": result["deleted_count"]},
        )
        await db.commit()
    return success_response(data=result)


# ---------------------------------------------------------------------------
# Phase K: Governed Simulation Scenarios (Simulation-Only)
# ---------------------------------------------------------------------------


class ScenarioRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_key: str = Field(default="repeated_connection_burst", min_length=1, max_length=128)
    idempotency_key: str | None = Field(default=None, max_length=128)


class ScenarioReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["approve", "reject", "cancel"]
    comment: str = Field(default="", max_length=1000)


@router.get("/governance/scenarios")
async def list_scenarios_route(
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.governance.scenario_service import BUILTIN_SCENARIOS, list_scenarios

    tid = _tenant_uuid(current_user)
    items = await list_scenarios(db, tenant_id=tid, limit=limit)
    catalog = [
        {"scenario_key": k, "title": v["title"], "category": v["category"], "is_synthetic": True}
        for k, v in BUILTIN_SCENARIOS.items()
    ]
    return success_response(data={"items": items, "catalog": catalog})


@router.post("/governance/scenarios/run", status_code=status.HTTP_201_CREATED)
async def run_scenario_route(
    body: ScenarioRunRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.governance.scenario_service import run_scenario_proposal

    tid = _tenant_uuid(current_user)
    try:
        data = await run_scenario_proposal(
            db,
            tenant_id=tid,
            scenario_key=body.scenario_key,
            actor=str(getattr(current_user, "username", "operator")),
            idempotency_key=body.idempotency_key,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


@router.post("/governance/scenarios/{scenario_id}/review")
async def review_scenario_route(
    scenario_id: str,
    body: ScenarioReviewRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.governance.scenario_service import advance_scenario_after_review
    from backend_api.governance.store import DecisionConflictError, SelfApprovalForbiddenError

    tid = _tenant_uuid(current_user)
    try:
        data = await advance_scenario_after_review(
            db,
            tenant_id=tid,
            scenario_id=scenario_id,
            action=body.action,
            reviewer=str(getattr(current_user, "username", "operator")),
            comment=body.comment,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SelfApprovalForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except DecisionConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


# ---------------------------------------------------------------------------
# Phase V2/V3: Synthetic Defence Evaluations & Integration Contracts
# ---------------------------------------------------------------------------


@router.get("/governance/evaluations")
async def list_evaluations_route(
    limit: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.governance.evaluation import list_evaluations

    tid = _tenant_uuid(current_user)
    items = await list_evaluations(db, tenant_id=tid, limit=limit)
    return success_response(data={"items": items})


@router.post("/governance/evaluations/run", status_code=status.HTTP_201_CREATED)
async def run_evaluation_route(
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.governance.evaluation import run_and_persist_evaluation

    tid = _tenant_uuid(current_user)
    data = await run_and_persist_evaluation(
        db,
        tenant_id=tid,
        actor=str(getattr(current_user, "username", "operator")),
    )
    await db.commit()
    return success_response(data=data)


@router.get("/governance/integrations/contracts")
async def list_integration_contracts_route(
    current_user: User = Depends(require_capability("alerts:read")),
):
    from backend_api.governance.integration_contracts import list_integration_contracts

    items = list_integration_contracts()
    return success_response(
        data={
            "mode": "simulation_only",
            "live_enforcement_available": False,
            "items": items,
        }
    )


# ---------------------------------------------------------------------------
# Phase W: Multi-Agent Role Registry, Controlled Delegation & Messaging
# ---------------------------------------------------------------------------


class AgentRoleRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role_key: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=128)
    description: str = Field(default="", max_length=1000)
    version: str = Field(default="1.0.0", max_length=32)
    capabilities: list[str] = Field(default_factory=list)
    allowed_delegate_roles: list[str] = Field(default_factory=list)
    default_budget: dict[str, int] | None = None
    requires_human_approval: bool = False
    lifecycle_state: str = Field(default="active", max_length=32)


class DelegateTaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parent_task_id: UUID
    from_role: str = Field(..., min_length=1, max_length=64)
    to_role: str = Field(..., min_length=1, max_length=64)
    goal: str = Field(..., min_length=1, max_length=2000)
    idempotency_key: str | None = Field(default=None, max_length=128)
    requested_budget: dict[str, int] | None = None


class CancelDelegationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(default="Parent task cancelled", max_length=500)


class AgentMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: UUID
    sender_role: str = Field(..., min_length=1, max_length=64)
    recipient_role: str = Field(..., min_length=1, max_length=64)
    message_type: Literal["request", "response", "finding", "handoff", "failure", "escalation"]
    payload: dict[str, Any] = Field(default_factory=dict)
    provenance: str = Field(default="multi_agent_runtime", max_length=128)
    parent_task_id: UUID | None = None
    hop_count: int = Field(default=0, ge=0, le=12)


@router.get("/multi-agent/roles")
async def list_multi_agent_roles_route(
    include_archived: bool = Query(default=False),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.multi_agent import list_agent_roles

    tid = _tenant_uuid(current_user)
    items = await list_agent_roles(db, tenant_id=tid, include_archived=include_archived)
    return success_response(data={"items": items, "simulation_only": True})


@router.post("/multi-agent/roles", status_code=status.HTTP_201_CREATED)
async def register_multi_agent_role_route(
    body: AgentRoleRegisterRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.multi_agent import MultiAgentError, register_agent_role

    tid = _tenant_uuid(current_user)
    try:
        data = await register_agent_role(
            db,
            tenant_id=tid,
            role_key=body.role_key,
            name=body.name,
            description=body.description,
            version=body.version,
            capabilities=body.capabilities,
            allowed_delegate_roles=body.allowed_delegate_roles,
            default_budget=body.default_budget,
            requires_human_approval=body.requires_human_approval,
            lifecycle_state=body.lifecycle_state,
            actor=str(getattr(current_user, "username", "operator")),
        )
    except MultiAgentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


@router.get("/multi-agent/delegations")
async def list_multi_agent_delegations_route(
    parent_task_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=250),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.multi_agent import list_delegations

    tid = _tenant_uuid(current_user)
    items = await list_delegations(db, tenant_id=tid, parent_task_id=parent_task_id, limit=limit)
    return success_response(data={"items": items, "simulation_only": True})


@router.post("/multi-agent/delegations", status_code=status.HTTP_201_CREATED)
async def create_multi_agent_delegation_route(
    body: DelegateTaskRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.multi_agent import (
        DelegationBudgetError,
        DelegationCycleError,
        DelegationForbiddenError,
        MultiAgentError,
        delegate_task,
    )

    tid = _tenant_uuid(current_user)
    try:
        data = await delegate_task(
            db,
            tenant_id=tid,
            parent_task_id=body.parent_task_id,
            from_role=body.from_role,
            to_role=body.to_role,
            goal=body.goal,
            actor=str(getattr(current_user, "username", "operator")),
            idempotency_key=body.idempotency_key,
            requested_budget=body.requested_budget,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DelegationForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (DelegationCycleError, DelegationBudgetError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except MultiAgentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


@router.post("/multi-agent/delegations/{root_task_id}/cancel")
async def cancel_multi_agent_delegation_route(
    root_task_id: UUID,
    body: CancelDelegationRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.multi_agent import cancel_delegation_tree

    tid = _tenant_uuid(current_user)
    try:
        data = await cancel_delegation_tree(
            db,
            tenant_id=tid,
            root_task_id=root_task_id,
            reason=body.reason,
            actor=str(getattr(current_user, "username", "operator")),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


@router.get("/multi-agent/messages")
async def list_multi_agent_messages_route(
    task_id: UUID | None = Query(default=None),
    trace_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=250),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.multi_agent import list_agent_messages

    tid = _tenant_uuid(current_user)
    items = await list_agent_messages(db, tenant_id=tid, task_id=task_id, trace_id=trace_id, limit=limit)
    return success_response(data={"items": items})


@router.post("/multi-agent/messages", status_code=status.HTTP_201_CREATED)
async def send_multi_agent_message_route(
    body: AgentMessageRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.multi_agent import (
        DelegationCycleError,
        MultiAgentError,
        send_agent_message,
    )

    tid = _tenant_uuid(current_user)
    try:
        data = await send_agent_message(
            db,
            tenant_id=tid,
            task_id=body.task_id,
            sender_role=body.sender_role,
            recipient_role=body.recipient_role,
            message_type=body.message_type,
            payload=body.payload,
            provenance=body.provenance,
            parent_task_id=body.parent_task_id,
            hop_count=body.hop_count,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DelegationCycleError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except MultiAgentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


# ---------------------------------------------------------------------------
# Phase X: Autonomous Investigation Workspace (Simulation-Only)
# ---------------------------------------------------------------------------


class InvestigationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1, max_length=256)
    summary: str = Field(default="", max_length=2000)
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    trace_id: str | None = Field(default=None, max_length=128)
    scenario_id: str | None = Field(default=None, max_length=128)
    task_id: str | None = Field(default=None, max_length=128)
    evidence_refs: list[str] = Field(default_factory=list)


class InvestigationEntryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["verified_fact", "ai_hypothesis"]
    statement: str = Field(..., min_length=1, max_length=1500)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    uncertainty: str = Field(default="", max_length=500)
    evidence_refs: list[str] = Field(default_factory=list)
    provenance: str = Field(default="analyst", max_length=128)


class InvestigationStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["open", "in_review", "awaiting_approval", "closed", "archived"]
    comment: str = Field(default="", max_length=500)


@router.get("/investigations")
async def list_investigations_route(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=250),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.investigation import list_investigations

    tid = _tenant_uuid(current_user)
    items = await list_investigations(db, tenant_id=tid, status_filter=status_filter, limit=limit)
    return success_response(data={"items": items, "simulation_only": True})


@router.post("/investigations", status_code=status.HTTP_201_CREATED)
async def create_investigation_route(
    body: InvestigationCreateRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.investigation import InvestigationError, create_investigation

    tid = _tenant_uuid(current_user)
    try:
        data = await create_investigation(
            db,
            tenant_id=tid,
            title=body.title,
            summary=body.summary,
            severity=body.severity,
            trace_id=body.trace_id,
            scenario_id=body.scenario_id,
            task_id=body.task_id,
            evidence_refs=body.evidence_refs,
            actor=str(getattr(current_user, "username", "operator")),
        )
    except InvestigationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


@router.get("/investigations/{investigation_id}")
async def get_investigation_route(
    investigation_id: str,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.investigation import get_investigation

    tid = _tenant_uuid(current_user)
    try:
        data = await get_investigation(db, tenant_id=tid, investigation_id=investigation_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return success_response(data=data)


@router.post("/investigations/{investigation_id}/entries", status_code=status.HTTP_201_CREATED)
async def add_investigation_entry_route(
    investigation_id: str,
    body: InvestigationEntryRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.investigation import InvestigationError, add_investigation_entry

    tid = _tenant_uuid(current_user)
    try:
        data = await add_investigation_entry(
            db,
            tenant_id=tid,
            investigation_id=investigation_id,
            kind=body.kind,
            statement=body.statement,
            confidence=body.confidence,
            uncertainty=body.uncertainty,
            evidence_refs=body.evidence_refs,
            provenance=body.provenance,
            actor=str(getattr(current_user, "username", "operator")),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvestigationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


@router.post("/investigations/{investigation_id}/status")
async def transition_investigation_status_route(
    investigation_id: str,
    body: InvestigationStatusRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.investigation import (
        InvestigationError,
        transition_investigation_status,
    )

    tid = _tenant_uuid(current_user)
    try:
        data = await transition_investigation_status(
            db,
            tenant_id=tid,
            investigation_id=investigation_id,
            new_status=body.status,
            comment=body.comment,
            actor=str(getattr(current_user, "username", "operator")),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvestigationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


# ---------------------------------------------------------------------------
# Phase Y: Advanced Knowledge & Memory Maturity
# ---------------------------------------------------------------------------


class KnowledgeCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1, max_length=256)
    content: str = Field(..., min_length=1, max_length=8000)
    knowledge_type: Literal[
        "verified_fact",
        "hypothesis",
        "observation",
        "lesson_learned",
        "investigation_summary",
        "recommendation",
        "policy_rule",
        "historical_decision",
        "superseded",
    ] = "observation"
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    verification_status: str | None = Field(default=None, max_length=32)
    provenance: str = Field(default="operator", max_length=128)
    subject_key: str = Field(default="", max_length=128)
    evidence_refs: list[str] = Field(default_factory=list)
    investigation_id: str | None = Field(default=None, max_length=128)
    task_id: str | None = Field(default=None, max_length=128)
    trace_id: str | None = Field(default=None, max_length=128)
    tags: list[str] = Field(default_factory=list)


class KnowledgeSupersedeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1, max_length=256)
    content: str = Field(..., min_length=1, max_length=8000)
    knowledge_type: str | None = Field(default=None, max_length=64)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    evidence_refs: list[str] = Field(default_factory=list)
    provenance: str = Field(default="operator_revision", max_length=128)


class KnowledgeLessonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    investigation_id: str = Field(..., min_length=1, max_length=128)
    title: str = Field(..., min_length=1, max_length=256)
    content: str = Field(..., min_length=1, max_length=8000)
    evidence_refs: list[str] = Field(default_factory=list)
    trace_id: str | None = Field(default=None, max_length=128)


@router.get("/knowledge/conflicts")
async def list_knowledge_conflicts_route(
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.knowledge_service import detect_knowledge_conflicts

    tid = _tenant_uuid(current_user)
    items = await detect_knowledge_conflicts(db, tenant_id=tid)
    return success_response(data={"items": items, "count": len(items)})


@router.get("/knowledge/investigation/{investigation_id}")
async def get_investigation_knowledge_route(
    investigation_id: str,
    q: str = Query(default="", max_length=256),
    role_key: str = Query(default="investigation", max_length=64),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.knowledge_service import retrieve_knowledge_for_investigation

    tid = _tenant_uuid(current_user)
    data = await retrieve_knowledge_for_investigation(
        db,
        tenant_id=tid,
        investigation_id=investigation_id,
        query=q,
        role_key=role_key,
        limit=limit,
    )
    return success_response(data=data)


@router.post("/knowledge/from-investigation", status_code=status.HTTP_201_CREATED)
async def create_investigation_lesson_route(
    body: KnowledgeLessonRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.knowledge_service import KnowledgeError, record_investigation_lesson

    tid = _tenant_uuid(current_user)
    try:
        data = await record_investigation_lesson(
            db,
            tenant_id=tid,
            investigation_id=body.investigation_id,
            title=body.title,
            content=body.content,
            evidence_refs=body.evidence_refs,
            trace_id=body.trace_id,
            actor=str(getattr(current_user, "username", "operator")),
        )
    except KnowledgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


@router.get("/knowledge")
async def search_knowledge_route(
    q: str = Query(default="", max_length=256),
    knowledge_type: str | None = Query(default=None, max_length=64),
    verification_status: str | None = Query(default=None, max_length=32),
    role_key: str | None = Query(default=None, max_length=64),
    investigation_id: str | None = Query(default=None, max_length=128),
    include_superseded: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.knowledge_service import search_knowledge_records

    tid = _tenant_uuid(current_user)
    items = await search_knowledge_records(
        db,
        tenant_id=tid,
        query=q,
        knowledge_type=knowledge_type,
        verification_status=verification_status,
        role_key=role_key,
        investigation_id=investigation_id,
        include_superseded=include_superseded,
        limit=limit,
    )
    return success_response(
        data={
            "items": items,
            "retrieval_mode": "hybrid_keyword_tag_recency_confidence_provenance",
            "semantic_vector_enabled": False,
        }
    )


@router.post("/knowledge", status_code=status.HTTP_201_CREATED)
async def create_knowledge_route(
    body: KnowledgeCreateRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.knowledge_service import KnowledgeError, create_knowledge_record

    tid = _tenant_uuid(current_user)
    try:
        data = await create_knowledge_record(
            db,
            tenant_id=tid,
            title=body.title,
            content=body.content,
            knowledge_type=body.knowledge_type,
            confidence=body.confidence,
            verification_status=body.verification_status,
            provenance=body.provenance,
            subject_key=body.subject_key,
            evidence_refs=body.evidence_refs,
            investigation_id=body.investigation_id,
            task_id=body.task_id,
            trace_id=body.trace_id,
            tags=body.tags,
            actor=str(getattr(current_user, "username", "operator")),
        )
    except KnowledgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


@router.post("/knowledge/{knowledge_id}/supersede")
async def supersede_knowledge_route(
    knowledge_id: str,
    body: KnowledgeSupersedeRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.knowledge_service import KnowledgeError, supersede_knowledge_record

    tid = _tenant_uuid(current_user)
    try:
        data = await supersede_knowledge_record(
            db,
            tenant_id=tid,
            knowledge_id=knowledge_id,
            title=body.title,
            content=body.content,
            knowledge_type=body.knowledge_type,
            confidence=body.confidence,
            evidence_refs=body.evidence_refs,
            provenance=body.provenance,
            actor=str(getattr(current_user, "username", "operator")),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except KnowledgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


# ---------------------------------------------------------------------------
# Phase AB: Resilience & Recovery Planning (Simulation-Only)
# ---------------------------------------------------------------------------


class RecoveryPlanCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1, max_length=256)
    scenario_key: str = Field(default="custom", max_length=64)
    objective: str = Field(default="", max_length=1000)
    priority: str = Field(default="medium", max_length=32)
    dependencies: list[str] | None = None
    steps: list[str] | None = None
    verification_criteria: list[str] | None = None


class RecoveryVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verification_evidence: list[str] = Field(default_factory=list)
    lessons_learned: str = Field(default="", max_length=1000)


@router.get("/recovery/plans")
async def list_recovery_plans_route(
    limit: int = Query(default=100, ge=1, le=250),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.recovery_service import SYNTHETIC_FAILURE_SCENARIOS, list_recovery_plans

    tid = _tenant_uuid(current_user)
    items = await list_recovery_plans(db, tenant_id=tid, limit=limit)
    return success_response(
        data={
            "items": items,
            "scenarios": SYNTHETIC_FAILURE_SCENARIOS,
            "is_simulated": True,
            "enforcement_executed": False,
        }
    )


@router.post("/recovery/plans", status_code=status.HTTP_201_CREATED)
async def create_recovery_plan_route(
    body: RecoveryPlanCreateRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.recovery_service import RecoveryPlanError, create_recovery_plan

    tid = _tenant_uuid(current_user)
    try:
        data = await create_recovery_plan(
            db,
            tenant_id=tid,
            title=body.title,
            scenario_key=body.scenario_key,
            objective=body.objective,
            priority=body.priority,
            dependencies=body.dependencies,
            steps=body.steps,
            verification_criteria=body.verification_criteria,
            actor=str(getattr(current_user, "username", "operator")),
        )
    except RecoveryPlanError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


@router.post("/recovery/plans/{plan_id}/approve")
async def approve_recovery_plan_route(
    plan_id: str,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.recovery_service import RecoveryPlanError, approve_recovery_plan

    tid = _tenant_uuid(current_user)
    try:
        data = await approve_recovery_plan(
            db,
            tenant_id=tid,
            plan_id=plan_id,
            reviewer=str(getattr(current_user, "username", "operator")),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RecoveryPlanError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


@router.post("/recovery/plans/{plan_id}/verify")
async def verify_recovery_plan_route(
    plan_id: str,
    body: RecoveryVerifyRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.recovery_service import RecoveryPlanError, simulate_and_verify_recovery

    tid = _tenant_uuid(current_user)
    try:
        data = await simulate_and_verify_recovery(
            db,
            tenant_id=tid,
            plan_id=plan_id,
            verification_evidence=body.verification_evidence,
            lessons_learned=body.lessons_learned,
            actor=str(getattr(current_user, "username", "operator")),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RecoveryPlanError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


# ---------------------------------------------------------------------------
# Phase AC: Distributed Runtime & Autonomous Delegation Dispatch
# ---------------------------------------------------------------------------


class DispatchBatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parent_task_id: UUID
    from_role: str = Field(..., min_length=1, max_length=64)
    assignments: list[dict[str, Any]] = Field(..., min_length=1, max_length=25)


@router.get("/runtime/dispatch/overview")
async def runtime_dispatch_overview_route(
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.autonomous_dispatch import get_runtime_dispatch_overview

    tid = _tenant_uuid(current_user)
    data = await get_runtime_dispatch_overview(db, tenant_id=tid)
    return success_response(data=data)


@router.post("/runtime/dispatch/batch", status_code=status.HTTP_201_CREATED)
async def dispatch_batch_route(
    body: DispatchBatchRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.autonomous_dispatch import dispatch_delegation_batch
    from backend_api.runtime.multi_agent import (
        DelegationBudgetError,
        DelegationCycleError,
        DelegationForbiddenError,
        MultiAgentError,
    )

    tid = _tenant_uuid(current_user)
    try:
        data = await dispatch_delegation_batch(
            db,
            tenant_id=tid,
            parent_task_id=body.parent_task_id,
            from_role=body.from_role,
            assignments=body.assignments,
            actor=str(getattr(current_user, "username", "operator")),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DelegationForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (DelegationCycleError, DelegationBudgetError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (MultiAgentError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


@router.post("/runtime/dispatch/{parent_task_id}/aggregate")
async def aggregate_dispatch_route(
    parent_task_id: UUID,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.autonomous_dispatch import aggregate_parent_results

    tid = _tenant_uuid(current_user)
    try:
        data = await aggregate_parent_results(
            db,
            tenant_id=tid,
            parent_task_id=parent_task_id,
            actor=str(getattr(current_user, "username", "operator")),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


# ---------------------------------------------------------------------------
# Phase AL: Unified Autonomous Intelligence Engine (Simulation-Only)
# ---------------------------------------------------------------------------


class IntelligenceCycleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_key: str | None = Field(default=None, max_length=64)
    query: str = Field(default="synthetic", max_length=256)
    expected_review_required: bool = True
    include_unsupported_hypothesis: bool = False


@router.post("/intelligence/run", status_code=status.HTTP_201_CREATED)
async def run_intelligence_cycle_route(
    body: IntelligenceCycleRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.intelligence_engine import run_autonomous_intelligence_cycle

    tid = _tenant_uuid(current_user)
    data = await run_autonomous_intelligence_cycle(
        db,
        tenant_id=tid,
        scenario_key=body.scenario_key,
        query=body.query,
        actor=str(getattr(current_user, "username", "operator")),
        expected_review_required=body.expected_review_required,
        include_unsupported_hypothesis=body.include_unsupported_hypothesis,
    )
    await db.commit()
    return success_response(data=data)


# ---------------------------------------------------------------------------
# Unified AI Defence Engine (Simulation-Only 13-Stage Lifecycle)
# ---------------------------------------------------------------------------


class DefenceEngineRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_key: str | None = Field(default=None, max_length=64)
    traffic_scenario: str = Field(default="mixed_activity", max_length=64)
    use_llm: bool = False
    expected_review_required: bool = True


@router.get("/defence-engine/status")
async def get_defence_engine_status_route(
    current_user: User = Depends(require_capability("alerts:read")),
):
    from backend_api.runtime.ai_defence_engine import get_defence_engine_status

    return success_response(data=get_defence_engine_status())


@router.get("/defence-engine/runs")
async def list_defence_engine_runs_route(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.ai_defence_engine import list_defence_engine_runs

    items = await list_defence_engine_runs(db, tenant_id=_tenant_uuid(current_user), limit=limit)
    return success_response(data={"items": items, "count": len(items), "is_simulated": True})


@router.post("/defence-engine/run", status_code=status.HTTP_201_CREATED)
async def run_defence_engine_route(
    body: DefenceEngineRunRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.runtime.ai_defence_engine import run_ai_defence_cycle

    data = await run_ai_defence_cycle(
        db,
        tenant_id=_tenant_uuid(current_user),
        scenario_key=body.scenario_key,
        traffic_scenario=body.traffic_scenario,
        actor=str(getattr(current_user, "username", "operator")),
        use_llm=body.use_llm,
        expected_review_required=body.expected_review_required,
    )
    await db.commit()
    return success_response(data=data)


class WorkspaceChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str | None = Field(default=None, max_length=128)
    message: str = Field(min_length=1, max_length=4000)
    history: list[dict[str, str]] = Field(default_factory=list, max_length=20)
    agent: str = Field(default="PhantomNet Agent", max_length=128)


WorkspaceChatRequest.model_rebuild()


@router.post("/workspace/chat", status_code=status.HTTP_201_CREATED)
async def workspace_chat_route(
    body: WorkspaceChatRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Persist an AI Workspace message and return a live reply from the active LLM provider."""
    from backend_api.gateway_service.llm_client import LlmProviderClient, scrub_sensitive_text
    from backend_api.shared.execution_event_repository import ExecutionEventRepository

    tid = _tenant_uuid(current_user)
    actor = str(getattr(current_user, "username", "operator"))
    user_text = body.message.strip()
    parsed_sid = None
    if body.session_id:
        try:
            parsed_sid = UUID(body.session_id)
        except ValueError:
            parsed_sid = None

    repo = ExecutionEventRepository()
    await repo.append_event(
        db,
        tenant_id=tid,
        session_id=parsed_sid,
        actor=actor,
        action="session.message",
        message=scrub_sensitive_text(user_text)[:500],
    )

    pub = get_public_provider_status()
    active_key = pub.get("active_provider")
    cfg = get_runtime_provider_config(active_key) if active_key else {}
    runtime_provider = cfg.get("runtime_provider") or (
        "openai_compatible" if (active_key or "").startswith("custom_") else active_key
    )

    safe_history = [
        {
            "role": "assistant" if m.get("role") == "assistant" else "user",
            "content": str(m.get("content") or "")[:2000],
        }
        for m in body.history[-10:]
        if isinstance(m, dict) and m.get("content")
    ]
    safe_history.append({"role": "user", "content": user_text})

    client = LlmProviderClient(
        provider=runtime_provider or None,
        api_key=cfg.get("api_key") or None,
        model=cfg.get("model") or None,
        ollama_url=cfg.get("base_url") if runtime_provider == "ollama" else None,
        base_url=cfg.get("base_url") if runtime_provider != "ollama" else None,
        timeout=20.0,
    )

    if client.configured:
        res = client.complete_chat(
            system_prompt=(
                f"You are {body.agent} inside PhantomNet, an autonomous AI cyber-defence "
                "platform currently operating in simulation-only mode (enforcement_enabled=false). "
                "Be concise, factual, and evidence-first."
            ),
            messages=safe_history,
            temperature=0.2,
            max_tokens=400,
        )
        if res.ok and res.text:
            reply_text = scrub_sensitive_text(res.text.strip())
            mode = "llm"
            provider_out = active_key or res.provider
            model_out = res.model
            latency_ms = res.latency_ms
        else:
            reply_text = (
                f"LLM provider unavailable ({res.error_code or 'error'}). "
                "Your message was saved to the session audit trail."
            )
            mode = "fallback"
            provider_out = active_key or res.provider
            model_out = res.model
            latency_ms = res.latency_ms
    else:
        reply_text = (
            "No LLM provider is currently configured. Add one in /providers to enable live replies. "
            "Your message was saved to the session audit trail."
        )
        mode = "unconfigured"
        provider_out = None
        model_out = None
        latency_ms = 0

    await repo.append_event(
        db,
        tenant_id=tid,
        session_id=parsed_sid,
        actor=body.agent,
        action="session.reply",
        message=reply_text[:500],
        payload={"mode": mode, "provider": provider_out, "model": model_out},
    )
    await db.commit()
    return success_response(
        data={
            "session_id": body.session_id,
            "user_message": user_text,
            "reply": reply_text,
            "agent": body.agent,
            "mode": mode,
            "provider": provider_out,
            "model": model_out,
            "latency_ms": latency_ms,
        }
    )


# ---------------------------------------------------------------------------
# Phase AN: Continuous Synthetic Defence Evaluation Laboratory
# ---------------------------------------------------------------------------


class EvaluationLabRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_ids: list[str] | None = None


@router.get("/governance/evaluation-lab/scenarios")
async def list_eval_lab_scenarios_route(
    current_user: User = Depends(require_capability("alerts:read")),
):
    from backend_api.governance.evaluation_lab import BUILTIN_LAB_SCENARIOS, SCENARIO_LIBRARY_VERSION

    return success_response(
        data={
            "library_version": SCENARIO_LIBRARY_VERSION,
            "count": len(BUILTIN_LAB_SCENARIOS),
            "items": [s.to_dict() for s in BUILTIN_LAB_SCENARIOS],
            "is_synthetic": True,
            "enforcement_enabled": False,
        }
    )


@router.post("/governance/evaluation-lab/run", status_code=status.HTTP_201_CREATED)
async def run_eval_lab_route(
    body: EvaluationLabRunRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.governance.evaluation_lab import run_and_persist_lab_evaluation

    tid = _tenant_uuid(current_user)
    try:
        data = await run_and_persist_lab_evaluation(
            db,
            tenant_id=tid,
            actor=str(getattr(current_user, "username", "operator")),
            scenario_ids=body.scenario_ids,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return success_response(data=data)


@router.get("/governance/evaluation-lab/runs")
async def list_eval_lab_runs_route(
    limit: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.governance.evaluation_lab import list_lab_runs

    tid = _tenant_uuid(current_user)
    items = await list_lab_runs(db, tenant_id=tid, limit=limit)
    return success_response(data={"items": items, "count": len(items)})
