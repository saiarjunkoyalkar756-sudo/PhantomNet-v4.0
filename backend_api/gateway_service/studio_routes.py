"""Tenant-scoped REST API for Phase 5 Agent Studio, Templates, Conversations & Playground."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.core.response import success_response
from backend_api.gateway_service.llm_client import LlmProviderClient, wrap_untrusted_log
from backend_api.iam_service.policy import require_capability
from backend_api.shared.database import (
    AgentConversationRow,
    AgentDefinitionRow,
    AgentMessageRow,
    AgentSessionRow,
    AgentTemplateRow,
    AgentVersionRow,
    TaskSessionRow,
    User,
    get_db,
)
from backend_api.shared.execution_event_repository import ExecutionEventRepository


router = APIRouter(prefix="/api/platform", tags=["Agent Studio"])
_event_repo = ExecutionEventRepository()

AgentStatus = Literal["draft", "active", "archived"]

# Built-in general-purpose templates (zero offensive security templates)
BUILTIN_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "tpl-research",
        "name": "Research Assistant",
        "category": "research",
        "description": "Synthesizes documents, extracts key facts, and organizes cited summaries.",
        "visibility": "public",
        "builtin": True,
        "configuration": {
            "system_instructions": "Summarize accurately, distinguish facts from assumptions, and cite source excerpts.",
            "tools": ["text.stats", "text.extract_bullets"],
            "model_provider": "gemini",
            "model_name": "gemini-2.5-flash",
            "example_tasks": ["Summarize a product spec", "Extract requirements from meeting notes"],
        },
    },
    {
        "id": "tpl-writing",
        "name": "Writing Assistant",
        "category": "writing",
        "description": "Drafts clear docs, release notes, emails, and structured reports.",
        "visibility": "public",
        "builtin": True,
        "configuration": {
            "system_instructions": "Write concisely in plain language with clear headings and actionable bullets.",
            "tools": ["report.format_markdown"],
            "model_provider": "openai",
            "model_name": "gpt-4o-mini",
            "example_tasks": ["Draft release notes", "Rewrite a technical doc for clarity"],
        },
    },
    {
        "id": "tpl-coding",
        "name": "Coding Assistant",
        "category": "coding",
        "description": "Reviews code structure, explains logic, and proposes safe incremental refactors.",
        "visibility": "public",
        "builtin": True,
        "configuration": {
            "system_instructions": "Prefer minimal, well-tested changes and explain trade-offs clearly.",
            "tools": ["text.stats"],
            "model_provider": "ollama",
            "model_name": "qwen2.5-coder",
            "example_tasks": ["Review a Python function", "Draft unit test cases"],
        },
    },
    {
        "id": "tpl-data",
        "name": "Data Analyst",
        "category": "data",
        "description": "Breaks down structured datasets, extracts key metrics, and formats reports.",
        "visibility": "public",
        "builtin": True,
        "configuration": {
            "system_instructions": "Present quantitative findings accurately and note missing data explicitly.",
            "tools": ["text.stats", "report.format_markdown"],
            "model_provider": "gemini",
            "model_name": "gemini-2.5-flash",
            "example_tasks": ["Summarize weekly KPIs", "Format a metrics report"],
        },
    },
    {
        "id": "tpl-support",
        "name": "Customer Support Assistant",
        "category": "support",
        "description": "Drafts polite, accurate replies and organizes common troubleshooting steps.",
        "visibility": "public",
        "builtin": True,
        "configuration": {
            "system_instructions": "Respond empathetically, ask clarifying questions when needed, and avoid guessing.",
            "tools": ["text.extract_bullets"],
            "model_provider": "openai",
            "model_name": "gpt-4o-mini",
            "example_tasks": ["Draft a reply to a setup question", "Build an FAQ checklist"],
        },
    },
    {
        "id": "tpl-productivity",
        "name": "Personal Productivity Assistant",
        "category": "productivity",
        "description": "Turns notes and messages into prioritized checklists and crisp summaries.",
        "visibility": "public",
        "builtin": True,
        "configuration": {
            "system_instructions": "Organize tasks by priority and highlight blockers and next actions.",
            "tools": ["text.extract_bullets", "report.format_markdown"],
            "model_provider": "ollama",
            "model_name": "llama3.2",
            "example_tasks": ["Organize meeting action items", "Prepare a daily focus plan"],
        },
    },
    {
        "id": "tpl-workflow",
        "name": "Workflow Automation Assistant",
        "category": "automation",
        "description": "Decomposes multi-step projects into ordered dependencies and checkpoints.",
        "visibility": "public",
        "builtin": True,
        "configuration": {
            "system_instructions": "Break objectives into clear, idempotent steps with explicit human confirmation gates.",
            "tools": ["text.extract_bullets", "report.format_markdown"],
            "model_provider": "gemini",
            "model_name": "gemini-2.5-flash",
            "example_tasks": ["Plan a documentation rollout", "Create an onboarding workflow"],
        },
    },
]


def _tenant_uuid(user: User) -> UUID:
    return UUID(str(user.tenant_id))


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt is not None else None


def _snapshot(row: AgentDefinitionRow) -> dict[str, Any]:
    return {
        "name": row.name,
        "description": row.description,
        "category": row.category,
        "tags": list(row.tags or []),
        "system_instructions": row.system_instructions,
        "model_provider": row.model_provider,
        "model_name": row.model_name,
        "configuration": dict(row.configuration or {}),
        "status": row.status,
    }


def _serialize_agent(row: AgentDefinitionRow) -> dict[str, Any]:
    return {
        "id": str(row.id),
        **_snapshot(row),
        "current_version": row.current_version,
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def _serialize_conversation(row: AgentConversationRow) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "agent_id": str(row.agent_id),
        "session_id": str(row.session_id) if row.session_id else None,
        "title": row.title,
        "status": row.status,
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def _serialize_message(row: AgentMessageRow) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "conversation_id": str(row.conversation_id),
        "role": row.role,
        "content": row.content,
        "metadata": dict(row.metadata_json or {}),
        "created_at": _iso(row.created_at),
    }


# ---------------------------------------------------------------------------
# Request Schemas (strict extra="forbid")
# ---------------------------------------------------------------------------


def _validate_agent_configuration(cfg: dict[str, Any]) -> dict[str, Any]:
    out = dict(cfg or {})
    if "temperature" in out and out["temperature"] is not None:
        temp = float(out["temperature"])
        if temp < 0.0 or temp > 2.0:
            raise ValueError("configuration.temperature must be between 0.0 and 2.0.")
        out["temperature"] = temp
    if "max_tokens" in out and out["max_tokens"] is not None:
        mt = int(out["max_tokens"])
        if mt < 1 or mt > 8192:
            raise ValueError("configuration.max_tokens must be between 1 and 8192.")
        out["max_tokens"] = mt
    return out


class AgentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=256)
    description: str = Field(default="", max_length=2000)
    category: str = Field(default="general", min_length=1, max_length=64)
    tags: list[str] = Field(default_factory=list, max_length=20)
    system_instructions: str = Field(default="", max_length=16000)
    model_provider: str | None = Field(default=None, max_length=64)
    model_name: str | None = Field(default=None, max_length=128)
    configuration: dict[str, Any] = Field(default_factory=dict)
    status: AgentStatus = "active"

    @field_validator("configuration")
    @classmethod
    def check_configuration(cls, value: dict[str, Any]) -> dict[str, Any]:
        return _validate_agent_configuration(value)


class AgentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=256)
    description: str | None = Field(default=None, max_length=2000)
    category: str | None = Field(default=None, min_length=1, max_length=64)
    tags: list[str] | None = Field(default=None, max_length=20)
    system_instructions: str | None = Field(default=None, max_length=16000)
    model_provider: str | None = Field(default=None, max_length=64)
    model_name: str | None = Field(default=None, max_length=128)
    configuration: dict[str, Any] | None = None
    status: AgentStatus | None = None
    change_summary: str = Field(default="Updated agent configuration", max_length=512)

    @field_validator("configuration")
    @classmethod
    def check_configuration(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        return None if value is None else _validate_agent_configuration(value)


class TemplateCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=256)
    description: str = Field(default="", max_length=2000)
    category: str = Field(default="productivity", max_length=64)
    visibility: Literal["private", "public"] = "private"
    configuration: dict[str, Any] = Field(default_factory=dict)


class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: UUID
    title: str = Field(min_length=1, max_length=512)


class ConversationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=1, max_length=512)
    status: Literal["active", "archived"] | None = None


class MessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1, max_length=16000)
    client_message_id: str | None = Field(default=None, max_length=128)
    generate_reply: bool = False


class PlaygroundTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: UUID
    prompt: str = Field(min_length=1, max_length=16000)


# ---------------------------------------------------------------------------
# Agents CRUD + Versioning + Duplicate + Restore
# ---------------------------------------------------------------------------


@router.get("/agents")
async def list_agents(
    status_filter: AgentStatus | None = Query(default=None, alias="status"),
    include_archived: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    filters = [AgentDefinitionRow.tenant_id == tid]
    if status_filter is not None:
        filters.append(AgentDefinitionRow.status == status_filter)
    elif not include_archived:
        filters.append(AgentDefinitionRow.status != "archived")

    total = (await db.execute(select(func.count(AgentDefinitionRow.id)).where(*filters))).scalar_one()
    rows = (
        await db.execute(
            select(AgentDefinitionRow)
            .where(*filters)
            .order_by(AgentDefinitionRow.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    return success_response(data={"items": [_serialize_agent(r) for r in rows], "total": int(total), "limit": limit, "offset": offset})


@router.post("/agents", status_code=status.HTTP_201_CREATED)
async def create_agent(
    body: AgentCreate,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    row = AgentDefinitionRow(
        tenant_id=tid,
        name=body.name.strip(),
        description=body.description.strip(),
        category=body.category.strip(),
        tags=[t.strip() for t in body.tags if t.strip()],
        system_instructions=body.system_instructions,
        model_provider=body.model_provider,
        model_name=body.model_name,
        configuration=dict(body.configuration),
        status=body.status,
        current_version=1,
    )
    db.add(row)
    await db.flush()
    db.add(
        AgentVersionRow(
            tenant_id=tid,
            agent_id=row.id,
            version_number=1,
            snapshot=_snapshot(row),
            change_summary="Initial version",
        )
    )
    await _event_repo.append_event(
        db,
        tenant_id=tid,
        actor=str(getattr(current_user, "username", "operator")),
        action="agent.created",
        message=f"Created agent '{row.name}'.",
    )
    return success_response(data=_serialize_agent(row))


@router.get("/agents/{agent_id}")
async def get_agent(
    agent_id: UUID,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    row = (
        await db.execute(select(AgentDefinitionRow).where(AgentDefinitionRow.id == agent_id, AgentDefinitionRow.tenant_id == tid))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Agent not found.")
    return success_response(data=_serialize_agent(row))


@router.patch("/agents/{agent_id}")
async def update_agent(
    agent_id: UUID,
    body: AgentUpdate,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    row = (
        await db.execute(select(AgentDefinitionRow).where(AgentDefinitionRow.id == agent_id, AgentDefinitionRow.tenant_id == tid))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Agent not found.")

    if body.name is not None:
        row.name = body.name.strip()
    if body.description is not None:
        row.description = body.description.strip()
    if body.category is not None:
        row.category = body.category.strip()
    if body.tags is not None:
        row.tags = [t.strip() for t in body.tags if t.strip()]
    if body.system_instructions is not None:
        row.system_instructions = body.system_instructions
    if body.model_provider is not None:
        row.model_provider = body.model_provider
    if body.model_name is not None:
        row.model_name = body.model_name
    if body.configuration is not None:
        row.configuration = dict(body.configuration)
    if body.status is not None:
        row.status = body.status

    row.current_version = int(row.current_version) + 1
    await db.flush()
    db.add(
        AgentVersionRow(
            tenant_id=tid,
            agent_id=row.id,
            version_number=row.current_version,
            snapshot=_snapshot(row),
            change_summary=body.change_summary,
        )
    )
    await db.flush()
    return success_response(data=_serialize_agent(row))


@router.delete("/agents/{agent_id}")
async def archive_agent(
    agent_id: UUID,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Soft-delete (archive) an agent definition so version history and conversations remain intact."""
    tid = _tenant_uuid(current_user)
    row = (
        await db.execute(select(AgentDefinitionRow).where(AgentDefinitionRow.id == agent_id, AgentDefinitionRow.tenant_id == tid))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Agent not found.")
    row.status = "archived"
    await db.flush()
    return success_response(data=_serialize_agent(row))


@router.post("/agents/{agent_id}/duplicate", status_code=status.HTTP_201_CREATED)
async def duplicate_agent(
    agent_id: UUID,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    src = (
        await db.execute(select(AgentDefinitionRow).where(AgentDefinitionRow.id == agent_id, AgentDefinitionRow.tenant_id == tid))
    ).scalar_one_or_none()
    if src is None:
        raise HTTPException(status_code=404, detail="Agent not found.")
    clone = AgentDefinitionRow(
        tenant_id=tid,
        name=f"{src.name} (Copy)",
        description=src.description,
        category=src.category,
        tags=list(src.tags or []),
        system_instructions=src.system_instructions,
        model_provider=src.model_provider,
        model_name=src.model_name,
        configuration=dict(src.configuration or {}),
        status="draft",
        current_version=1,
    )
    db.add(clone)
    await db.flush()
    db.add(
        AgentVersionRow(
            tenant_id=tid,
            agent_id=clone.id,
            version_number=1,
            snapshot=_snapshot(clone),
            change_summary=f"Duplicated from {src.name}",
        )
    )
    await db.flush()
    return success_response(data=_serialize_agent(clone))


@router.get("/agents/{agent_id}/versions")
async def list_agent_versions(
    agent_id: UUID,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    rows = (
        await db.execute(
            select(AgentVersionRow)
            .where(AgentVersionRow.tenant_id == tid, AgentVersionRow.agent_id == agent_id)
            .order_by(AgentVersionRow.version_number.desc())
        )
    ).scalars().all()
    return success_response(
        data={
            "items": [
                {
                    "id": str(r.id),
                    "agent_id": str(r.agent_id),
                    "version_number": r.version_number,
                    "snapshot": dict(r.snapshot or {}),
                    "change_summary": r.change_summary,
                    "created_at": _iso(r.created_at),
                }
                for r in rows
            ]
        }
    )


@router.post("/agents/{agent_id}/restore/{version_id}")
async def restore_agent_version(
    agent_id: UUID,
    version_id: UUID,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    agent = (
        await db.execute(select(AgentDefinitionRow).where(AgentDefinitionRow.id == agent_id, AgentDefinitionRow.tenant_id == tid))
    ).scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found.")
    ver = (
        await db.execute(
            select(AgentVersionRow).where(
                AgentVersionRow.id == version_id,
                AgentVersionRow.agent_id == agent_id,
                AgentVersionRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    if ver is None:
        raise HTTPException(status_code=404, detail="Agent version not found.")

    snap = dict(ver.snapshot or {})
    agent.name = snap.get("name", agent.name)
    agent.description = snap.get("description", agent.description)
    agent.category = snap.get("category", agent.category)
    agent.tags = list(snap.get("tags", []))
    agent.system_instructions = snap.get("system_instructions", agent.system_instructions)
    agent.model_provider = snap.get("model_provider")
    agent.model_name = snap.get("model_name")
    agent.configuration = dict(snap.get("configuration", {}))
    agent.current_version = int(agent.current_version) + 1
    await db.flush()
    db.add(
        AgentVersionRow(
            tenant_id=tid,
            agent_id=agent.id,
            version_number=agent.current_version,
            snapshot=_snapshot(agent),
            change_summary=f"Restored from version {ver.version_number}",
        )
    )
    await db.flush()
    return success_response(data=_serialize_agent(agent))


@router.get("/agents/{agent_id}/usage")
async def get_agent_usage(
    agent_id: UUID,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """Return real persisted conversation, message, and task counts for an agent."""
    tid = _tenant_uuid(current_user)
    agent = (
        await db.execute(
            select(AgentDefinitionRow).where(
                AgentDefinitionRow.id == agent_id,
                AgentDefinitionRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found.")

    conv_count = (
        await db.execute(
            select(func.count(AgentConversationRow.id)).where(
                AgentConversationRow.tenant_id == tid,
                AgentConversationRow.agent_id == agent.id,
            )
        )
    ).scalar_one()
    msg_count = (
        await db.execute(
            select(func.count(AgentMessageRow.id))
            .join(AgentConversationRow, AgentMessageRow.conversation_id == AgentConversationRow.id)
            .where(
                AgentConversationRow.tenant_id == tid,
                AgentConversationRow.agent_id == agent.id,
            )
        )
    ).scalar_one()
    task_count = (
        await db.execute(
            select(func.count(TaskSessionRow.id)).where(
                TaskSessionRow.tenant_id == tid,
                TaskSessionRow.agent_key == agent.name,
            )
        )
    ).scalar_one()
    return success_response(
        data={
            "agent_id": str(agent.id),
            "conversations": int(conv_count),
            "messages": int(msg_count),
            "tasks": int(task_count),
            "current_version": int(agent.current_version),
        }
    )


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------


@router.get("/templates")
async def list_templates(
    category: str | None = Query(default=None),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    rows = (
        await db.execute(
            select(AgentTemplateRow)
            .where((AgentTemplateRow.tenant_id == tid) | (AgentTemplateRow.visibility == "public"))
            .order_by(AgentTemplateRow.created_at.desc())
        )
    ).scalars().all()
    items = list(BUILTIN_TEMPLATES) + [
        {
            "id": str(r.id),
            "name": r.name,
            "description": r.description,
            "category": r.category,
            "visibility": r.visibility,
            "builtin": False,
            "configuration": dict(r.configuration or {}),
            "created_at": _iso(r.created_at),
        }
        for r in rows
    ]
    if category:
        items = [t for t in items if t["category"] == category]
    return success_response(data={"items": items})


@router.post("/templates", status_code=status.HTTP_201_CREATED)
async def create_template(
    body: TemplateCreate,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    row = AgentTemplateRow(
        tenant_id=tid,
        name=body.name.strip(),
        description=body.description.strip(),
        category=body.category.strip(),
        visibility=body.visibility,
        configuration=dict(body.configuration),
    )
    db.add(row)
    await db.flush()
    return success_response(
        data={
            "id": str(row.id),
            "name": row.name,
            "description": row.description,
            "category": row.category,
            "visibility": row.visibility,
            "builtin": False,
            "configuration": dict(row.configuration or {}),
            "created_at": _iso(row.created_at),
        }
    )


# ---------------------------------------------------------------------------
# Persistent Conversations & Messages
# ---------------------------------------------------------------------------


@router.get("/conversations")
async def list_conversations(
    agent_id: UUID | None = Query(default=None),
    include_archived: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    filters = [AgentConversationRow.tenant_id == tid]
    if agent_id is not None:
        filters.append(AgentConversationRow.agent_id == agent_id)
    if not include_archived:
        filters.append(AgentConversationRow.status != "archived")
    total = (await db.execute(select(func.count(AgentConversationRow.id)).where(*filters))).scalar_one()
    rows = (
        await db.execute(
            select(AgentConversationRow)
            .where(*filters)
            .order_by(AgentConversationRow.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    return success_response(
        data={
            "items": [_serialize_conversation(r) for r in rows],
            "total": int(total),
            "limit": limit,
            "offset": offset,
        }
    )


@router.post("/conversations", status_code=status.HTTP_201_CREATED)
async def create_conversation(
    body: ConversationCreate,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    agent = (
        await db.execute(
            select(AgentDefinitionRow).where(
                AgentDefinitionRow.id == body.agent_id,
                AgentDefinitionRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found.")

    ses = AgentSessionRow(tenant_id=tid, user_id=getattr(current_user, "id", None), title=body.title.strip(), agent_key=agent.name, status="active")
    db.add(ses)
    await db.flush()

    conv = AgentConversationRow(
        tenant_id=tid,
        agent_id=agent.id,
        session_id=ses.id,
        title=body.title.strip(),
        status="active",
    )
    db.add(conv)
    await db.flush()
    return success_response(data=_serialize_conversation(conv))


@router.patch("/conversations/{conversation_id}")
async def update_conversation(
    conversation_id: UUID,
    body: ConversationUpdate,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    conv = (
        await db.execute(
            select(AgentConversationRow).where(
                AgentConversationRow.id == conversation_id,
                AgentConversationRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if body.title is not None:
        conv.title = body.title.strip()
    if body.status is not None:
        conv.status = body.status
    await db.flush()
    return success_response(data=_serialize_conversation(conv))


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(
    conversation_id: UUID,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    conv = (
        await db.execute(
            select(AgentConversationRow.id).where(
                AgentConversationRow.id == conversation_id,
                AgentConversationRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    total = (
        await db.execute(
            select(func.count(AgentMessageRow.id)).where(
                AgentMessageRow.tenant_id == tid,
                AgentMessageRow.conversation_id == conversation_id,
            )
        )
    ).scalar_one()
    rows = (
        await db.execute(
            select(AgentMessageRow)
            .where(AgentMessageRow.tenant_id == tid, AgentMessageRow.conversation_id == conversation_id)
            .order_by(AgentMessageRow.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    return success_response(
        data={
            "items": [_serialize_message(r) for r in rows],
            "total": int(total),
            "limit": limit,
            "offset": offset,
        }
    )


async def _generate_assistant_reply(
    db: AsyncSession,
    *,
    tid: UUID,
    conv: AgentConversationRow,
) -> AgentMessageRow:
    agent = (
        await db.execute(
            select(AgentDefinitionRow).where(
                AgentDefinitionRow.id == conv.agent_id,
                AgentDefinitionRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    history_rows = (
        await db.execute(
            select(AgentMessageRow)
            .where(AgentMessageRow.tenant_id == tid, AgentMessageRow.conversation_id == conv.id)
            .order_by(AgentMessageRow.created_at.asc())
            .limit(20)
        )
    ).scalars().all()

    provider_pref = (agent.model_provider if agent else None) or None
    model_pref = (agent.model_name if agent else None) or None
    cfg = dict(agent.configuration or {}) if agent else {}
    temperature = cfg.get("temperature")
    max_tokens = cfg.get("max_tokens")
    system_prompt = (
        f"Agent: {agent.name}\n{agent.system_instructions}"
        if agent
        else "You are a helpful general-purpose assistant."
    )
    chat_messages = [
        {
            "role": "assistant" if r.role == "assistant" else "user",
            "content": r.content,
        }
        for r in history_rows
        if (r.metadata_json or {}).get("status", "ok") == "ok"
    ]

    pool_meta: dict[str, Any] = {}
    env_pool = None
    if not provider_pref:
        from backend_api.gateway_service.provider_pool import build_provider_pool_from_env

        env_pool = build_provider_pool_from_env(use_singleton=True)

    if env_pool is not None:
        pooled = env_pool.execute_chat(
            system_prompt=system_prompt,
            messages=chat_messages,
            temperature=temperature if temperature is not None else 0.2,
            max_tokens=max_tokens if max_tokens is not None else 512,
        )
        result = pooled.result
        pool_meta = {
            "profile_used": pooled.profile_used,
            "fallback_used": pooled.fallback_used,
            "fallback_reason": pooled.fallback_reason,
            "attempt_count": len(pooled.attempts),
        }
    else:
        client = LlmProviderClient(provider=provider_pref, model=model_pref)
        result = client.complete_chat(
            system_prompt=system_prompt,
            messages=chat_messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
    if result.ok and result.text is not None:
        reply_row = AgentMessageRow(
            tenant_id=tid,
            conversation_id=conv.id,
            role="assistant",
            content=result.text,
            metadata_json={
                "status": "ok",
                "provider": result.provider,
                "model": result.model,
                "latency_ms": result.latency_ms,
                "usage": result.usage,
                "agent_version": int(agent.current_version) if agent else None,
                **pool_meta,
            },
        )
    else:
        reply_row = AgentMessageRow(
            tenant_id=tid,
            conversation_id=conv.id,
            role="assistant",
            content=result.error_message or "Assistant reply unavailable.",
            metadata_json={
                "status": "failed",
                "error_code": result.error_code or "provider_error",
                "provider": result.provider,
                "model": result.model,
                "latency_ms": result.latency_ms,
                "usage": None,
                "agent_version": int(agent.current_version) if agent else None,
            },
        )
    db.add(reply_row)
    conv.updated_at = datetime.now(timezone.utc)
    await db.flush()
    return reply_row


@router.post("/conversations/{conversation_id}/messages", status_code=status.HTTP_201_CREATED)
async def post_message(
    conversation_id: UUID,
    body: MessageCreate,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    conv = (
        await db.execute(
            select(AgentConversationRow).where(
                AgentConversationRow.id == conversation_id,
                AgentConversationRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    # Prevent duplicate user submissions when client supplies an idempotency key.
    if body.client_message_id:
        existing_rows = (
            await db.execute(
                select(AgentMessageRow)
                .where(
                    AgentMessageRow.tenant_id == tid,
                    AgentMessageRow.conversation_id == conv.id,
                    AgentMessageRow.role == "user",
                )
                .order_by(AgentMessageRow.created_at.desc())
                .limit(50)
            )
        ).scalars().all()
        for existing in existing_rows:
            if (existing.metadata_json or {}).get("client_message_id") == body.client_message_id:
                return success_response(data=_serialize_message(existing))

    meta: dict[str, Any] = {"status": "ok"}
    if body.client_message_id:
        meta["client_message_id"] = body.client_message_id
    msg = AgentMessageRow(
        tenant_id=tid,
        conversation_id=conv.id,
        role="user",
        content=body.content.strip(),
        metadata_json=meta,
    )
    db.add(msg)
    conv.updated_at = datetime.now(timezone.utc)
    await db.flush()

    if not body.generate_reply:
        return success_response(data=_serialize_message(msg))

    reply = await _generate_assistant_reply(db, tid=tid, conv=conv)
    return success_response(
        data={
            **_serialize_message(msg),
            "assistant_message": _serialize_message(reply),
        }
    )


@router.post("/conversations/{conversation_id}/messages/{message_id}/retry")
async def retry_message_reply(
    conversation_id: UUID,
    message_id: UUID,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Retry generating an assistant reply without losing conversation history."""
    tid = _tenant_uuid(current_user)
    conv = (
        await db.execute(
            select(AgentConversationRow).where(
                AgentConversationRow.id == conversation_id,
                AgentConversationRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    target = (
        await db.execute(
            select(AgentMessageRow).where(
                AgentMessageRow.id == message_id,
                AgentMessageRow.conversation_id == conv.id,
                AgentMessageRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(status_code=404, detail="Message not found.")

    reply = await _generate_assistant_reply(db, tid=tid, conv=conv)
    return success_response(data=_serialize_message(reply))


# ---------------------------------------------------------------------------
# Playground Test Endpoint (honest status, never fabricates tokens/results)
# ---------------------------------------------------------------------------


@router.post("/playground/test")
async def playground_test(
    body: PlaygroundTestRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    agent = (
        await db.execute(
            select(AgentDefinitionRow).where(
                AgentDefinitionRow.id == body.agent_id,
                AgentDefinitionRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found.")

    cfg = dict(agent.configuration or {})
    env_pool = None
    if not agent.model_provider:
        from backend_api.gateway_service.provider_pool import build_provider_pool_from_env

        env_pool = build_provider_pool_from_env(use_singleton=True)

    client = LlmProviderClient(provider=agent.model_provider or None, model=agent.model_name or None)
    if env_pool is not None:
        import json as _json

        pooled = env_pool.execute_chat(
            system_prompt=f"Agent: {agent.name}\n{agent.system_instructions}\nReturn JSON: {{\"response\": \"...\"}}",
            messages=[{"role": "user", "content": wrap_untrusted_log(body.prompt, max_chars=4000)}],
            temperature=cfg.get("temperature") if cfg.get("temperature") is not None else 0.2,
            max_tokens=cfg.get("max_tokens") if cfg.get("max_tokens") is not None else 512,
        )
        result = pooled.result
        if result.ok and result.text and result.data is None:
            try:
                parsed = _json.loads(result.text)
                if isinstance(parsed, dict):
                    from backend_api.gateway_service.llm_client import LlmCallResult

                    result = LlmCallResult(
                        ok=True,
                        provider=result.provider,
                        model=result.model,
                        text=result.text,
                        data=parsed,
                        usage=result.usage,
                        latency_ms=result.latency_ms,
                    )
            except Exception:
                pass
    else:
        result = client.complete_json_detailed(
            system_prompt=f"Agent: {agent.name}\n{agent.system_instructions}\nReturn JSON: {{\"response\": \"...\"}}",
            user_prompt=wrap_untrusted_log(body.prompt, max_chars=4000),
            temperature=cfg.get("temperature"),
            max_tokens=cfg.get("max_tokens"),
        )
    if not result.ok:
        return success_response(
            data={
                "agent_id": str(agent.id),
                "provider": result.provider,
                "model": result.model,
                "configured": client.configured,
                "error_code": result.error_code,
                "response": None,
                "latency_ms": result.latency_ms,
                "usage": None,
                "message": result.error_message or "Configured provider call failed.",
            }
        )
    raw = result.data or {}
    return success_response(
        data={
            "agent_id": str(agent.id),
            "provider": result.provider,
            "model": result.model,
            "configured": True,
            "error_code": None,
            "response": str(raw.get("response", raw)),
            "latency_ms": result.latency_ms,
            "usage": result.usage,
            "message": "Executed against configured provider.",
        }
    )
