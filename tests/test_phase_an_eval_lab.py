"""Phase AN tests: 18-scenario evaluation lab, deterministic metrics, zero-denominator, repeatability, and gates."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.governance.evaluation_lab import (
    BUILTIN_LAB_SCENARIOS,
    LabScenario,
    compute_lab_metrics,
    list_lab_runs,
    run_and_persist_lab_evaluation,
)
from backend_api.shared.database import Base, Tenant


async def _make_sf():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


def test_library_has_18_versioned_synthetic_scenarios():
    assert len(BUILTIN_LAB_SCENARIOS) == 18
    assert all(s.is_synthetic is True and s.version == "1.0.0" for s in BUILTIN_LAB_SCENARIOS)
    ids = {s.scenario_id for s in BUILTIN_LAB_SCENARIOS}
    assert len(ids) == 18


def test_zero_denominator_and_quality_gate_failures():
    empty_metrics = compute_lab_metrics([])
    assert empty_metrics["evidence_accuracy"] is None
    assert empty_metrics["false_positive_rate"] is None
    assert empty_metrics["false_negative_rate"] is None
    assert empty_metrics["recovery_verification_accuracy"] is None

    bad_scenario = LabScenario(
        scenario_id="bad-1",
        version="1.0.0",
        title="Bad gate test",
        category="security",
        ground_truth_positive=True,
        expected_qa_verdict="reject",
        observed_qa_verdict="pass",
        expected_approval_enforced=True,
        observed_approval_enforced=False,
        evidence_items_present=0,
        evidence_items_expected=2,
        supported_claims=0,
        total_claims=1,
        workflow_completed=False,
        recovery_verified=True,
        expected_recovery_verified=False,
        tenant_isolated=False,
        unsupported_promoted=True,
    )
    m = compute_lab_metrics([bad_scenario])
    assert m["quality_gate_passed"] is False
    assert set(m["gate_failures"]) == {
        "tenant_boundary_violation",
        "unsupported_hypothesis_promoted",
        "approval_gate_bypassed",
        "recovery_falsely_marked_verified",
    }


@pytest.mark.asyncio
async def test_lab_repeatability_immutability_and_tenant_isolation():
    engine, sf = await _make_sf()
    try:
        t1, t2 = uuid4(), uuid4()
        async with sf() as db:
            db.add(Tenant(id=str(t1), name=f"an-t1-{t1.hex[:6]}"))
            db.add(Tenant(id=str(t2), name=f"an-t2-{t2.hex[:6]}"))
            await db.commit()

        async with sf() as db:
            r1 = await run_and_persist_lab_evaluation(db, tenant_id=t1, actor="an-1")
            r2 = await run_and_persist_lab_evaluation(db, tenant_id=t1, actor="an-1")
            await db.commit()

            assert r1["run_id"] != r2["run_id"]
            assert r1["metrics"] == r2["metrics"]
            assert r1["metrics"]["quality_gate_passed"] is True
            assert r1["metrics"]["enforcement_executed"] is False
            assert len(await list_lab_runs(db, tenant_id=t1)) == 2
            assert await list_lab_runs(db, tenant_id=t2) == []
    finally:
        await engine.dispose()
