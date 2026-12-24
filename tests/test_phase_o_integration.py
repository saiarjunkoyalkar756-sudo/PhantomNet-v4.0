"""Phase O integration tests: planner provider failover (N-1), engine budget enforcement (N-2), and worker profile (N-3)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.gateway_service.llm_client import LlmCallResult
from backend_api.gateway_service.provider_pool import ProviderFailoverPool, ProviderProfile
from backend_api.runtime.engine import AutonomousEngine
from backend_api.runtime.observability import ExecutionBudget
from backend_api.runtime.planner import AutonomousPlanner
from backend_api.runtime.usage_service import record_provider_usage
from backend_api.shared.database import Base, ExecutionEventRow, TaskSessionRow, Tenant


async def _make_session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class _FakeClient:
    def __init__(self, result: LlmCallResult):
        self._result = result

    def complete_chat(self, *, system_prompt, messages, temperature=0.2, max_tokens=512):
        return self._result


@pytest.mark.asyncio
async def test_planner_uses_provider_pool_failover_and_records_metadata():
    engine, sf = await _make_session_factory()
    try:
        tid, task_id = uuid4(), uuid4()
        now = datetime.now(timezone.utc)
        async with sf() as session:
            session.add(Tenant(id=str(tid), name=f"o1-{tid.hex[:6]}"))
            await session.flush()
            task = TaskSessionRow(
                id=task_id,
                tenant_id=tid,
                title="Summarize onboarding notes",
                priority="medium",
                status="planning",
                progress=0,
                agent_key="ops",
                checkpoint={},
                created_at=now,
                updated_at=now,
            )
            session.add(task)
            await session.commit()

        backup_json = json.dumps(
            {
                "complete": False,
                "summary": "Planned via backup provider",
                "intents": [
                    {
                        "idempotency_key": "step-1",
                        "intent_type": "summarize",
                        "title": "Draft onboarding summary",
                        "objective": "Create a concise summary.",
                        "priority": 10,
                        "depends_on": [],
                        "input_payload": {},
                    }
                ],
            }
        )
        clients = {
            "primary": _FakeClient(
                LlmCallResult(
                    ok=False,
                    provider="openai",
                    model="gpt-4o-mini",
                    error_code="rate_limited",
                    error_message="HTTP 429 sk-secret1234567890",
                )
            ),
            "backup": _FakeClient(
                LlmCallResult(
                    ok=True,
                    provider="ollama",
                    model="llama3.2",
                    text=backup_json,
                )
            ),
        }
        pool = ProviderFailoverPool(
            [
                ProviderProfile("primary", "openai", "gpt-4o-mini"),
                ProviderProfile("backup", "ollama", "llama3.2"),
            ],
            client_factory=lambda p: clients[p.name],
        )
        planner = AutonomousPlanner(provider_pool=pool)

        async with sf() as session:
            t = (await session.execute(select(TaskSessionRow).where(TaskSessionRow.id == task_id))).scalar_one()
            decision = await planner.plan_next(session, tenant_id=tid, task=t)
            await session.commit()

        assert decision.summary == "Planned via backup provider"
        assert len(decision.intents) == 1

        async with sf() as session:
            ev = (
                await session.execute(
                    select(ExecutionEventRow).where(
                        ExecutionEventRow.tenant_id == tid,
                        ExecutionEventRow.task_id == task_id,
                        ExecutionEventRow.action == "planner.plan_created",
                    )
                )
            ).scalar_one()
        p = ev.payload or {}
        assert p["plan_source"] == "llm"
        assert p["provider_used"] == "ollama"
        assert p["profile_used"] == "backup"
        assert p["fallback_used"] is True
        assert p["fallback_reason"] == "primary:rate_limited"
        assert p["attempt_count"] == 2
        assert "sk-secret1234567890" not in str(p)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_engine_enforces_token_budget_in_freeform_loop():
    engine, sf = await _make_session_factory()
    try:
        tid, task_id = uuid4(), uuid4()
        now = datetime.now(timezone.utc)
        async with sf() as session:
            session.add(Tenant(id=str(tid), name=f"o2-{tid.hex[:6]}"))
            await session.flush()
            task = TaskSessionRow(
                id=task_id,
                tenant_id=tid,
                title="Run free-form task under budget",
                priority="medium",
                status="queued",
                progress=0,
                agent_key="ops",
                checkpoint={},
                created_at=now,
                updated_at=now,
            )
            session.add(task)
            await session.flush()
            await record_provider_usage(
                session,
                tenant_id=tid,
                task_id=task_id,
                provider="openai",
                model="gpt-4o-mini",
                input_tokens=80,
                output_tokens=70,
            )
            await session.commit()

        runner = AutonomousEngine(
            sf,
            budget=ExecutionBudget(max_task_tokens=100, max_tenant_tokens=500, max_agent_turns=10),
        )
        final = await runner.run_task(tenant_id=tid, task_id=task_id)
        assert final.status == "failed"
        assert final.checkpoint["budget_status"]["status"] == "exhausted"
        assert final.checkpoint["budget_status"]["reason"] == "task_tokens"

        async with sf() as session:
            events = (
                await session.execute(
                    select(ExecutionEventRow.action).where(
                        ExecutionEventRow.tenant_id == tid,
                        ExecutionEventRow.task_id == task_id,
                    )
                )
            ).scalars().all()
        assert "task.budget_exhausted" in events
    finally:
        await engine.dispose()


def test_community_compose_defines_optional_durable_worker_profile():
    compose_path = Path("deploy/community/docker-compose.yml")
    data = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    worker = data["services"]["worker"]
    assert "worker" in worker["profiles"]
    assert "backend_api.runtime.durable_worker" in worker["command"]
    # Redis, Kafka, and Neo4j are NOT required by the durable PostgreSQL worker
    assert set(worker["depends_on"].keys()) == {"postgres", "migrate"}
