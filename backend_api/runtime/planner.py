"""Autonomous Planner — decomposes objectives into structured, idempotent intents."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.gateway_service.llm_client import LlmProviderClient, wrap_untrusted_log
from backend_api.shared.database import AgentIntentRow, MemoryRecordRow, TaskSessionRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository


class PlannedIntent(BaseModel):
    """Strictly validated structured intent emitted by the planner."""

    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(min_length=1, max_length=256)
    intent_type: str = Field(default="execute_step", min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=512)
    objective: str = Field(default="", max_length=4000)
    priority: int = Field(default=50, ge=1, le=100)
    depends_on: list[str] = Field(default_factory=list, max_length=20)
    input_payload: dict[str, Any] = Field(default_factory=dict)


class PlannerDecision(BaseModel):
    """Validated planner output deciding next intents or completion."""

    model_config = ConfigDict(extra="forbid")

    complete: bool = False
    summary: str = ""
    intents: list[PlannedIntent] = Field(default_factory=list, max_length=20)


class AutonomousPlanner:
    """Reads objective, memory, and prior results to produce next validated intents.

    Uses `LlmProviderClient` when configured; falls back cleanly to a deterministic
    multi-step productivity planner when no external provider is configured.
    """

    def __init__(
        self,
        *,
        llm_client: LlmProviderClient | None = None,
        event_repo: ExecutionEventRepository | None = None,
    ) -> None:
        self._llm = llm_client or LlmProviderClient()
        self._events = event_repo or ExecutionEventRepository()

    async def plan_next(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        task: TaskSessionRow,
        actor: str = "planner",
    ) -> PlannerDecision:
        agent_snapshot = (task.checkpoint or {}).get("agent_snapshot") or {}
        event_payload = {}
        if agent_snapshot.get("agent_id"):
            event_payload["agent_id"] = agent_snapshot["agent_id"]
            event_payload["agent_version"] = agent_snapshot.get("version_number")
            event_payload["model_provider"] = agent_snapshot.get("model_provider")
            event_payload["model_name"] = agent_snapshot.get("model_name")

        await self._events.append_event(
            session,
            tenant_id=tenant_id,
            task_id=task.id,
            session_id=task.agent_session_id,
            actor=actor,
            action="planner.started",
            message=f"Evaluating task '{task.title}'.",
            payload=event_payload,
        )

        existing = (
            await session.execute(
                select(AgentIntentRow).where(
                    AgentIntentRow.tenant_id == tenant_id,
                    AgentIntentRow.task_id == task.id,
                )
            )
        ).scalars().all()
        existing_keys = {i.idempotency_key for i in existing}
        completed_keys = {i.idempotency_key for i in existing if i.status == "completed"}

        memories = (
            await session.execute(
                select(MemoryRecordRow)
                .where(MemoryRecordRow.tenant_id == tenant_id)
                .order_by(MemoryRecordRow.updated_at.desc())
                .limit(10)
            )
        ).scalars().all()

        decision = self._decide(
            task=task,
            existing=existing,
            existing_keys=existing_keys,
            completed_keys=completed_keys,
            memories=memories,
            agent_snapshot=agent_snapshot,
        )

        # Never allow completion if there are still pending/claimed intents or zero completed work.
        has_unfinished = any(i.status in {"pending", "claimed"} for i in existing)
        if decision.complete and (has_unfinished or not completed_keys):
            decision = decision.model_copy(update={"complete": False})

        created = 0
        for item in decision.intents:
            if item.idempotency_key in existing_keys:
                continue
            row = AgentIntentRow(
                tenant_id=tenant_id,
                task_id=task.id,
                idempotency_key=item.idempotency_key,
                intent_type=item.intent_type,
                title=item.title,
                objective=item.objective,
                priority=item.priority,
                status="pending",
                depends_on_json=list(item.depends_on),
                input_payload=dict(item.input_payload),
                output_payload={},
            )
            session.add(row)
            existing_keys.add(item.idempotency_key)
            created += 1
            await self._events.append_event(
                session,
                tenant_id=tenant_id,
                task_id=task.id,
                session_id=task.agent_session_id,
                actor=actor,
                action="intent.created",
                message=f"Queued intent '{item.title}'.",
                payload={"idempotency_key": item.idempotency_key, "depends_on": item.depends_on},
            )

        await session.flush()
        await self._events.append_event(
            session,
            tenant_id=tenant_id,
            task_id=task.id,
            session_id=task.agent_session_id,
            actor=actor,
            action="planner.plan_created",
            message=decision.summary or f"Planner created {created} new intent(s); complete={decision.complete}.",
            payload={"created_count": created, "complete": decision.complete},
        )
        return decision

    def _decide(
        self,
        *,
        task: TaskSessionRow,
        existing: list[AgentIntentRow],
        existing_keys: set[str],
        completed_keys: set[str],
        memories: list[MemoryRecordRow],
        agent_snapshot: dict[str, Any] | None = None,
    ) -> PlannerDecision:
        if existing and all(i.status == "completed" for i in existing):
            return PlannerDecision(
                complete=True,
                summary=f"All {len(existing)} planned intents completed with persisted outputs.",
                intents=[],
            )

        snap = agent_snapshot or {}
        effective_llm = self._llm
        if self._llm.provider == "" and (snap.get("model_provider") or snap.get("model_name")):
            effective_llm = LlmProviderClient(
                provider=snap.get("model_provider") or None,
                model=snap.get("model_name") or None,
            )

        if not existing and effective_llm.configured:
            memory_context = "\n".join(f"- {m.title}: {m.content[:180]}" for m in memories)
            custom_instructions = str(snap.get("system_instructions") or "").strip()
            system_prompt = (
                f"You are a concise task planner for safe productivity workflows. Return valid JSON only."
                + (f"\nAgent Instructions:\n{custom_instructions}" if custom_instructions else "")
            )
            user_prompt = (
                f"Objective: {wrap_untrusted_log(task.title, max_chars=500)}\n"
                f"Details: {wrap_untrusted_log(task.summary, max_chars=1500)}\n"
                f"Relevant memory:\n{memory_context or '(none)'}\n"
                "Return JSON: {\"complete\": false, \"summary\": \"...\", \"intents\": ["
                "{\"idempotency_key\": \"...\", \"intent_type\": \"read_document|extract_requirements|summarize|generate_report\", "
                "\"title\": \"...\", \"objective\": \"...\", \"priority\": 10, \"depends_on\": [], \"input_payload\": {}}]}"
            )
            raw = effective_llm.complete_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
            )
            if isinstance(raw, dict):
                try:
                    parsed = PlannerDecision.model_validate(raw)
                    if parsed.intents:
                        return parsed
                except Exception:
                    pass  # Fall back cleanly to deterministic planner

        if not existing:
            # Deterministic safe 4-step productivity plan
            base_doc = task.summary or task.title
            intents = [
                PlannedIntent(
                    idempotency_key="read-source-doc",
                    intent_type="read_document",
                    title="Read approved source document",
                    objective=f"Load content for '{task.title}'.",
                    priority=10,
                    depends_on=[],
                    input_payload={"document": base_doc},
                ),
                PlannedIntent(
                    idempotency_key="extract-requirements",
                    intent_type="extract_requirements",
                    title="Extract structured requirements",
                    objective="Identify key requirements and deliverables from source text.",
                    priority=20,
                    depends_on=["read-source-doc"],
                    input_payload={"document": base_doc},
                ),
                PlannedIntent(
                    idempotency_key="create-summary",
                    intent_type="summarize",
                    title="Create structured summary",
                    objective="Synthesize extracted requirements into a concise summary.",
                    priority=30,
                    depends_on=["extract-requirements"],
                    input_payload={"title": task.title},
                ),
                PlannedIntent(
                    idempotency_key="generate-report",
                    intent_type="generate_report",
                    title="Generate final report",
                    objective="Compile persisted findings and summary into a final structured report.",
                    priority=40,
                    depends_on=["create-summary"],
                    input_payload={"title": task.title},
                ),
            ]
            return PlannerDecision(
                complete=False,
                summary="Generated 4-step deterministic productivity plan.",
                intents=[i for i in intents if i.idempotency_key not in existing_keys],
            )

        return PlannerDecision(
            complete=False,
            summary=f"Waiting for remaining intents ({len(completed_keys)}/{len(existing)} completed).",
            intents=[],
        )
