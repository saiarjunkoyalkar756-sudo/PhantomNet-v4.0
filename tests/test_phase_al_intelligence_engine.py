"""Phase AL tests: unified autonomous intelligence engine, evidence-grounded reasoning, and safety."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.runtime.intelligence_engine import (
    evaluate_reasoning_quality,
    run_autonomous_intelligence_cycle,
)
from backend_api.runtime.knowledge_service import create_knowledge_record
from backend_api.shared.database import Base, Tenant


async def _make_sf():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


def test_reasoning_quality_flags_unsupported_claims_and_false_positives():
    metrics = evaluate_reasoning_quality(
        facts=[{"evidence_refs": ["ev-1"]}, {"evidence_refs": []}],
        hypotheses=[{"evidence_refs": []}],
        completed_stages=["synthetic_scenario", "investigation_created"],
        conflicts=[{"subject_key": "rule_1"}],
        expected_review_required=False,
        recommended_review=True,
    )
    assert metrics["evidence_accuracy"] == 0.5
    assert metrics["unsupported_conclusions"] == 1
    assert metrics["contradictions_detected"] == 1
    assert metrics["false_positive"] is True
    assert metrics["enforcement_executed"] is False


@pytest.mark.asyncio
async def test_autonomous_intelligence_cycle_end_to_end_and_human_gate():
    engine, sf = await _make_sf()
    try:
        t1 = uuid4()
        async with sf() as db:
            db.add(Tenant(id=str(t1), name=f"al-t1-{t1.hex[:6]}"))
            await db.commit()

        async with sf() as db:
            # Seed conflicting knowledge to ensure engine detects contradictions
            await create_knowledge_record(
                db,
                tenant_id=t1,
                title="Rule enabled",
                content="Synthetic rule is enabled for batch traffic.",
                knowledge_type="verified_fact",
                subject_key="al_rule",
                evidence_refs=["ev-a"],
            )
            await create_knowledge_record(
                db,
                tenant_id=t1,
                title="Rule disabled hypothesis",
                content="Synthetic rule is disabled for batch traffic.",
                knowledge_type="hypothesis",
                subject_key="al_rule",
            )

            res = await run_autonomous_intelligence_cycle(
                db,
                tenant_id=t1,
                query="synthetic",
                actor="al-tester",
                include_unsupported_hypothesis=True,
            )
            await db.commit()

            assert res["status"] == "awaiting_approval"
            assert res["can_self_approve"] is False
            assert res["is_synthetic"] is True
            assert res["is_simulated"] is True
            assert res["enforcement_executed"] is False
            assert res["dispatched_count"] == 3
            assert res["contradictions_detected"] == 1
            assert "hypothesis_missing_evidence_ref" in res["missing_evidence"]
            assert res["reasoning_metrics"]["unsupported_conclusions"] == 1
            assert res["reasoning_metrics"]["investigation_completeness"] == 1.0
    finally:
        await engine.dispose()
