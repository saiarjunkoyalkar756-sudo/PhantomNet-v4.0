"""Autonomous Planner — decomposes objectives into structured, idempotent intents."""

from __future__ import annotations

import hashlib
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


def compute_open_fingerprint(intents: list[AgentIntentRow]) -> str:
    """Stable digest of current intent keys and statuses for quiet-mode suppression."""
    if not intents:
        return "empty"
    parts = sorted(f"{i.idempotency_key}:{i.status}:{i.attempts}" for i in intents)
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]


def validate_plan_dependencies(decision: PlannerDecision, existing_keys: set[str]) -> str | None:
    """Return an error message if a plan contains duplicate keys, self-deps, or unknown deps."""
    seen: set[str] = set()
    for intent in decision.intents:
        if intent.idempotency_key in seen:
            return f"Duplicate intent idempotency_key '{intent.idempotency_key}'."
        seen.add(intent.idempotency_key)
    known = existing_keys | seen
    for intent in decision.intents:
        for dep in intent.depends_on:
            if dep == intent.idempotency_key:
                return f"Intent '{intent.idempotency_key}' cannot depend on itself."
            if dep not in known:
                return f"Intent '{intent.idempotency_key}' depends on unknown key '{dep}'."
    return None


class AutonomousPlanner:
    """Reads objective, memory, and prior results to produce next validated intents.

    Uses `LlmProviderClient` when configured; falls back cleanly to a deterministic
    multi-step productivity planner when no external provider is configured.
    """

    def __init__(
        self,
        *,
        llm_client: LlmProviderClient | None = None,
        provider_pool: Any | None = None,
        event_repo: ExecutionEventRepository | None = None,
    ) -> None:
        self._llm = llm_client or LlmProviderClient()
        if provider_pool is not None:
            self._provider_pool = provider_pool
        elif llm_client is None:
            from backend_api.gateway_service.provider_pool import build_provider_pool_from_env

            self._provider_pool = build_provider_pool_from_env(use_singleton=True)
        else:
            self._provider_pool = None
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

        from backend_api.runtime.memory_service import format_untrusted_memory_context, search_memory_records

        ranked_memories = await search_memory_records(
            session,
            tenant_id=tenant_id,
            query=task.title or "",
            agent_key=getattr(task, "agent_key", None),
            limit=8,
        )
        # Load ORM rows only for the selected ranked IDs (preserving relevance order)
        selected_ids = [UUID(m["id"]) for m in ranked_memories]
        memories: list[MemoryRecordRow] = []
        if selected_ids:
            fetched = (
                await session.execute(
                    select(MemoryRecordRow).where(
                        MemoryRecordRow.tenant_id == tenant_id,
                        MemoryRecordRow.id.in_(selected_ids),
                    )
                )
            ).scalars().all()
            by_id = {str(r.id): r for r in fetched}
            memories = [by_id[m["id"]] for m in ranked_memories if m["id"] in by_id]

        _wrapped_ctx, memory_ids_used = format_untrusted_memory_context(
            ranked_memories,
            max_chars=2400,
        )

        decision, plan_source, plan_provider, plan_model = self._decide_with_source(
            task=task,
            existing=existing,
            existing_keys=existing_keys,
            completed_keys=completed_keys,
            memories=memories,
            agent_snapshot=agent_snapshot,
        )
        pool_meta = dict(getattr(self, "_last_pool_meta", None) or {})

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
        plan_payload: dict[str, Any] = {
            "created_count": created,
            "complete": decision.complete,
            "plan_source": plan_source,
            "memory_ids_used": memory_ids_used,
            "memory_count": len(memory_ids_used),
        }
        if plan_provider:
            plan_payload["provider"] = plan_provider
        if plan_model:
            plan_payload["model"] = plan_model
        if pool_meta:
            plan_payload.update(pool_meta)
        await self._events.append_event(
            session,
            tenant_id=tenant_id,
            task_id=task.id,
            session_id=task.agent_session_id,
            actor=actor,
            action="planner.plan_created",
            message=decision.summary or f"Planner created {created} new intent(s); complete={decision.complete}.",
            payload=plan_payload,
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
        decision, _, _, _ = self._decide_with_source(
            task=task,
            existing=existing,
            existing_keys=existing_keys,
            completed_keys=completed_keys,
            memories=memories,
            agent_snapshot=agent_snapshot,
        )
        return decision

    def _decide_with_source(
        self,
        *,
        task: TaskSessionRow,
        existing: list[AgentIntentRow],
        existing_keys: set[str],
        completed_keys: set[str],
        memories: list[MemoryRecordRow],
        agent_snapshot: dict[str, Any] | None = None,
    ) -> tuple[PlannerDecision, str, str | None, str | None]:
        if existing and all(i.status == "completed" for i in existing):
            return (
                PlannerDecision(
                    complete=True,
                    summary=f"All {len(existing)} planned intents completed with persisted outputs.",
                    intents=[],
                ),
                "reconcile",
                None,
                None,
            )

        snap = agent_snapshot or {}
        self._last_pool_meta: dict[str, Any] = {}
        effective_llm = self._llm
        if self._llm.provider == "" and (snap.get("model_provider") or snap.get("model_name")):
            effective_llm = LlmProviderClient(
                provider=snap.get("model_provider") or None,
                model=snap.get("model_name") or None,
            )

        if not existing and (self._provider_pool is not None or effective_llm.configured):
            memory_context = "\n".join(f"- {m.title}: {m.content[:180]}" for m in memories)
            safe_memory = wrap_untrusted_log(memory_context, max_chars=2500) if memory_context else "(none)"
            custom_instructions = str(snap.get("system_instructions") or "").strip()
            system_prompt = (
                f"You are a concise task planner for safe productivity workflows. Return valid JSON only."
                + (f"\nAgent Instructions:\n{custom_instructions}" if custom_instructions else "")
            )
            user_prompt = (
                f"Objective: {wrap_untrusted_log(task.title, max_chars=500)}\n"
                f"Details: {wrap_untrusted_log(task.summary, max_chars=1500)}\n"
                f"Relevant memory:\n{safe_memory}\n"
                "Return JSON: {\"complete\": false, \"summary\": \"...\", \"intents\": ["
                "{\"idempotency_key\": \"...\", \"intent_type\": \"read_document|extract_requirements|summarize|generate_report\", "
                "\"title\": \"...\", \"objective\": \"...\", \"priority\": 10, \"depends_on\": [], \"input_payload\": {}}]}"
            )
            raw: dict[str, Any] | None = None
            used_provider: str | None = effective_llm.provider or None
            used_model: str | None = effective_llm.model or None

            if self._provider_pool is not None:
                import json as _json

                pooled = self._provider_pool.execute_chat(
                    system_prompt=system_prompt,
                    messages=[{"role": "user", "content": user_prompt}],
                )
                self._last_pool_meta = {
                    "provider_used": pooled.provider_used,
                    "profile_used": pooled.profile_used,
                    "fallback_used": pooled.fallback_used,
                    "fallback_reason": pooled.fallback_reason,
                    "attempt_count": len(pooled.attempts),
                }
                if pooled.result.ok and pooled.result.text:
                    used_provider = pooled.provider_used
                    used_model = pooled.model_used
                    try:
                        parsed_json = _json.loads(pooled.result.text)
                        if isinstance(parsed_json, dict):
                            raw = parsed_json
                    except Exception:
                        raw = None
            else:
                raw = effective_llm.complete_json(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                )

            if isinstance(raw, dict):
                try:
                    parsed = PlannerDecision.model_validate(raw)
                    if parsed.intents and validate_plan_dependencies(parsed, existing_keys) is None:
                        return parsed, "llm", used_provider, used_model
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
            return (
                PlannerDecision(
                    complete=False,
                    summary="Generated 4-step deterministic productivity plan (fallback planner).",
                    intents=[i for i in intents if i.idempotency_key not in existing_keys],
                ),
                "deterministic_fallback",
                None,
                None,
            )

        return (
            PlannerDecision(
                complete=False,
                summary=f"Waiting for remaining intents ({len(completed_keys)}/{len(existing)} completed).",
                intents=[],
            ),
            "reconcile",
            None,
            None,
        )
