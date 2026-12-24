"""Phase R tests: Q-1 env-driven ProviderFailoverPool singleton & automatic planner/engine wiring."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.gateway_service.llm_client import LlmCallResult
from backend_api.gateway_service.provider_pool import (
    ProviderFailoverPool,
    build_provider_pool_from_env,
)
from backend_api.runtime.engine import AutonomousEngine
from backend_api.runtime.planner import AutonomousPlanner
from backend_api.shared.database import Base, ExecutionEventRow, TaskSessionRow, Tenant


class _FakeClient:
    def __init__(self, result: LlmCallResult):
        self._result = result

    def complete_chat(self, *, system_prompt, messages, temperature=0.2, max_tokens=512):
        return self._result


def test_build_provider_pool_from_env_unconfigured_and_singleton(monkeypatch):
    monkeypatch.delenv("PHANTOMNET_AI_PROVIDER", raising=False)
    monkeypatch.delenv("PHANTOMNET_AI_FALLBACK_PROVIDER", raising=False)
    assert build_provider_pool_from_env() is None

    env = {
        "PHANTOMNET_AI_PROVIDER": "openai",
        "PHANTOMNET_AI_MODEL": "gpt-4o-mini",
        "PHANTOMNET_AI_API_KEY": "sk-test-primary-key-1234",
        "PHANTOMNET_AI_FALLBACK_PROVIDER": "ollama",
        "PHANTOMNET_AI_FALLBACK_MODEL": "llama3.2",
        "PHANTOMNET_OLLAMA_URL": "http://127.0.0.1:11434",
    }
    pool = build_provider_pool_from_env(env)
    assert isinstance(pool, ProviderFailoverPool)
    snap = pool.get_health_snapshot()
    assert [s["name"] for s in snap] == ["primary", "fallback"]
    assert [s["provider"] for s in snap] == ["openai", "ollama"]
    assert "sk-test-primary-key-1234" not in str(snap)

    # Identical primary/fallback does not duplicate profile
    dup_env = {**env, "PHANTOMNET_AI_FALLBACK_PROVIDER": "openai"}
    dup_pool = build_provider_pool_from_env(dup_env)
    assert len(dup_pool.get_health_snapshot()) == 1

    # Singleton returns same instance for identical env config
    monkeypatch.setenv("PHANTOMNET_AI_PROVIDER", "ollama")
    monkeypatch.setenv("PHANTOMNET_AI_MODEL", "llama3.2")
    monkeypatch.setenv("PHANTOMNET_AI_FALLBACK_PROVIDER", "")
    s1 = build_provider_pool_from_env(use_singleton=True)
    s2 = build_provider_pool_from_env(use_singleton=True)
    assert s1 is not None
    assert s1 is s2


@pytest.mark.asyncio
async def test_autonomous_engine_uses_env_configured_pool_without_manual_injection(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    try:
        tid, task_id = uuid4(), uuid4()
        now = datetime.now(timezone.utc)
        async with sf() as session:
            session.add(Tenant(id=str(tid), name=f"r1-{tid.hex[:6]}"))
            await session.flush()
            session.add(
                TaskSessionRow(
                    id=task_id,
                    tenant_id=tid,
                    title="Auto failover task",
                    priority="medium",
                    status="queued",
                    progress=0,
                    agent_key="ops",
                    checkpoint={},
                    created_at=now,
                    updated_at=now,
                )
            )
            await session.commit()

        plan_json = json.dumps(
            {
                "complete": False,
                "summary": "Planned via auto-configured fallback",
                "intents": [
                    {
                        "idempotency_key": "r1-step",
                        "intent_type": "summarize",
                        "title": "Summarize R1",
                        "objective": "Summarize test.",
                        "priority": 10,
                        "depends_on": [],
                        "input_payload": {},
                    }
                ],
            }
        )
        fake_pool = build_provider_pool_from_env(
            {
                "PHANTOMNET_AI_PROVIDER": "openai",
                "PHANTOMNET_AI_API_KEY": "sk-auto-secret-123456",
                "PHANTOMNET_AI_FALLBACK_PROVIDER": "ollama",
                "PHANTOMNET_AI_FALLBACK_MODEL": "llama3.2",
            },
            client_factory=lambda p: (
                _FakeClient(
                    LlmCallResult(
                        ok=False,
                        provider="openai",
                        model="gpt-4o-mini",
                        error_code="rate_limited",
                        error_message="429 sk-auto-secret-123456",
                    )
                )
                if p.name == "primary"
                else _FakeClient(LlmCallResult(ok=True, provider="ollama", model="llama3.2", text=plan_json))
            ),
        )
        assert fake_pool is not None

        # Monkeypatch singleton builder so AutonomousPlanner() auto-resolves fake_pool
        monkeypatch.setattr(
            "backend_api.gateway_service.provider_pool.build_provider_pool_from_env",
            lambda *args, **kwargs: fake_pool,
        )
        planner = AutonomousPlanner()  # NO manual provider_pool passed!
        runner = AutonomousEngine(sf, planner=planner, max_iterations=4)
        await runner.run_task(tenant_id=tid, task_id=task_id)

        async with sf() as session:
            ev = (
                await session.execute(
                    select(ExecutionEventRow).where(
                        ExecutionEventRow.tenant_id == tid,
                        ExecutionEventRow.task_id == task_id,
                        ExecutionEventRow.action == "planner.plan_created",
                    )
                )
            ).scalars().first()
        assert ev is not None
        p = ev.payload or {}
        assert p["provider_used"] == "ollama"
        assert p["fallback_used"] is True
        assert p["fallback_reason"] == "primary:rate_limited"
        assert "sk-auto-secret-123456" not in str(p)
    finally:
        await engine.dispose()
