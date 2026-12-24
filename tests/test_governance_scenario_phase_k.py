"""Phase K tests: governed simulation scenario lifecycle, no self-approval, idempotency, isolation & trace."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.governance.scenario_service import (
    advance_scenario_after_review,
    list_scenarios,
    run_scenario_proposal,
)
from backend_api.governance.store import DecisionConflictError, SelfApprovalForbiddenError
from backend_api.shared.database import Base, ExecutionEventRow, MemoryRecordRow, Tenant


async def _make_session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest.mark.asyncio
async def test_full_scenario_lifecycle_with_trace_and_lesson_memory():
    engine, sf = await _make_session_factory()
    try:
        tid = uuid4()
        async with sf() as session:
            session.add(Tenant(id=str(tid), name=f"k-full-{tid.hex[:6]}"))
            await session.commit()

        async with sf() as session:
            proposed = await run_scenario_proposal(
                session,
                tenant_id=tid,
                scenario_key="repeated_connection_burst",
                actor="analyst-alice",
                idempotency_key="idem-burst-1",
                trace_id="trc_scn_12345",
            )
            await session.commit()

        assert proposed["is_synthetic"] is True
        assert proposed["is_simulated"] is True
        assert proposed["trace_id"] == "trc_scn_12345"
        assert proposed["deduplicated"] is False
        assert proposed["verified_facts"]
        assert proposed["ai_hypothesis"]
        assert proposed["status"] in {"awaiting_approval", "evaluating", "proposed"}

        # Duplicate submission with same idempotency_key returns existing scenario
        async with sf() as session:
            dup = await run_scenario_proposal(
                session,
                tenant_id=tid,
                scenario_key="repeated_connection_burst",
                actor="analyst-alice",
                idempotency_key="idem-burst-1",
            )
        assert dup["deduplicated"] is True
        assert dup["scenario_id"] == proposed["scenario_id"]

        # Human approval -> simulated response -> simulated verification -> lesson memory
        async with sf() as session:
            done = await advance_scenario_after_review(
                session,
                tenant_id=tid,
                scenario_id=proposed["scenario_id"],
                action="approve",
                reviewer="lead-bob",
                comment="Approved for simulation-only tabletop verification.",
            )
            await session.commit()

        assert done["status"] == "simulated"
        assert done["verification"]["verified"] is True
        assert done["verification"]["is_simulated"] is True
        assert done["lessons_memory_id"] is not None

        # Second approval attempt must fail with DecisionConflictError
        async with sf() as session:
            with pytest.raises(DecisionConflictError):
                await advance_scenario_after_review(
                    session,
                    tenant_id=tid,
                    scenario_id=proposed["scenario_id"],
                    action="approve",
                    reviewer="lead-bob",
                )

        # Verify trace continuity across execution events and persisted lesson memory
        async with sf() as session:
            events = (
                await session.execute(
                    select(ExecutionEventRow).where(ExecutionEventRow.tenant_id == tid)
                )
            ).scalars().all()
            assert any(e.action == "scenario.awaiting_approval" for e in events)
            assert any(e.action == "scenario.verified_simulation" for e in events)
            assert all((e.payload or {}).get("trace_id") == "trc_scn_12345" for e in events)

            lesson = (
                await session.execute(
                    select(MemoryRecordRow).where(MemoryRecordRow.tenant_id == tid)
                )
            ).scalar_one()
            assert "lesson_learned" in lesson.tags
            assert "trc_scn_12345" in lesson.content
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_no_self_approval_rejection_and_tenant_isolation():
    engine, sf = await _make_session_factory()
    try:
        t1, t2 = uuid4(), uuid4()
        async with sf() as session:
            session.add(Tenant(id=str(t1), name=f"k-t1-{t1.hex[:6]}"))
            session.add(Tenant(id=str(t2), name=f"k-t2-{t2.hex[:6]}"))
            await session.commit()

        async with sf() as session:
            scn = await run_scenario_proposal(
                session,
                tenant_id=t1,
                scenario_key="unusual_egress_pattern",
                actor="analyst-1",
            )
            await session.commit()

        # AI agent cannot approve its own decision
        async with sf() as session:
            with pytest.raises(SelfApprovalForbiddenError):
                await advance_scenario_after_review(
                    session,
                    tenant_id=t1,
                    scenario_id=scn["scenario_id"],
                    action="approve",
                    reviewer="phantomnet-scenario-agent",
                    reviewer_is_agent=True,
                )

        # Cross-tenant review and listing are strictly isolated
        async with sf() as session:
            assert await list_scenarios(session, tenant_id=t2) == []
            with pytest.raises(LookupError):
                await advance_scenario_after_review(
                    session,
                    tenant_id=t2,
                    scenario_id=scn["scenario_id"],
                    action="approve",
                    reviewer="foreign-admin",
                )

        # Human rejection closes scenario cleanly without simulating or writing lesson memory
        async with sf() as session:
            rej = await advance_scenario_after_review(
                session,
                tenant_id=t1,
                scenario_id=scn["scenario_id"],
                action="reject",
                reviewer="lead-reviewer",
                comment="Insufficient synthetic evidence.",
            )
            await session.commit()
        assert rej["status"] == "rejected"
        assert rej["simulation"] is None
        assert rej["verification"] is None
    finally:
        await engine.dispose()
