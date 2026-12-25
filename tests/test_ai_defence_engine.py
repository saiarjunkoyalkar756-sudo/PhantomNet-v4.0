"""End-to-end synthetic tests for the unified AI Defence Engine (simulation-only)."""
from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.runtime.ai_defence_engine import (
    DEFENCE_LIFECYCLE_STAGES,
    SPECIALIST_AGENTS,
    get_defence_engine_status,
    list_defence_engine_runs,
    run_ai_defence_cycle,
)
from backend_api.shared.database import Base


@pytest.mark.asyncio
async def test_defence_engine_status_and_13_stage_end_to_end() -> None:
    status = get_defence_engine_status()
    assert status["specialist_agent_count"] == 10
    assert len(SPECIALIST_AGENTS) == 10
    assert len(status["lifecycle_stages"]) == 13
    assert status["enforcement_enabled"] is False
    assert status["enforcement_executed"] is False
    assert status["is_simulated"] is True
    assert status["is_synthetic"] is True
    assert all(a["can_self_approve"] is False for a in status["specialist_agents"])

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    tenant_a = uuid4()
    tenant_b = uuid4()

    async with session_factory() as db:
        result = await run_ai_defence_cycle(
            db,
            tenant_id=tenant_a,
            traffic_scenario="mixed_activity",
            use_llm=False,
        )
        await db.commit()

        assert result["stage_count"] == 13
        assert tuple(result["completed_stages"]) == DEFENCE_LIFECYCLE_STAGES
        assert result["synthetic_event_count"] > 0
        assert result["evidence_refs"]
        assert result["risk_assessment"]["risk_tier"] in {"low", "medium", "high"}
        assert result["recommendation"]["requires_human_approval"] is True
        assert result["recommendation"]["can_self_approve"] is False
        assert result["reasoning"]["mode"] == "deterministic_fallback"
        assert result["approval"]["status"] == "awaiting_human_approval"
        assert result["approval"]["can_self_approve"] is False
        assert result["simulated_response"]["enforcement_executed"] is False
        assert result["simulated_response"]["is_simulated"] is True
        assert result["enforcement_enabled"] is False
        assert result["enforcement_executed"] is False
        assert result["recovery_plan_id"]
        assert result["evaluation_id"]
        assert len(result["specialist_agents_engaged"]) == 10

        # Persistence & strict tenant isolation
        runs_a = await list_defence_engine_runs(db, tenant_id=tenant_a)
        runs_b = await list_defence_engine_runs(db, tenant_id=tenant_b)
        assert len(runs_a) == 1
        assert runs_a[0]["run_id"] == result["run_id"]
        assert runs_b == []

    await engine.dispose()
