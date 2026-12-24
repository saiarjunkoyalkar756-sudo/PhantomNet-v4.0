"""Phase V2/V3 tests: synthetic defence evaluation metrics, tenant isolation, and integration contracts."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.governance.evaluation import (
    BUILTIN_EVALUATION_CASES,
    LabelledSyntheticCase,
    compute_evaluation_metrics,
    list_evaluations,
    run_and_persist_evaluation,
)
from backend_api.governance.integration_contracts import (
    BUILTIN_INTEGRATION_CONTRACTS,
    SimulationInvariantViolationError,
    list_integration_contracts,
)
from backend_api.shared.database import Base, ExecutionEventRow, Tenant


def test_compute_evaluation_metrics_exact_math():
    metrics = compute_evaluation_metrics(BUILTIN_EVALUATION_CASES)
    assert metrics["confusion_matrix"] == {"tp": 2, "fp": 1, "tn": 2, "fn": 0}
    assert metrics["precision"] == round(2 / 3, 4)
    assert metrics["recall"] == 1.0
    assert metrics["false_positive_rate"] == round(1 / 3, 4)
    assert metrics["decision_accuracy"] == 0.8
    assert metrics["policy_compliance"] == 1.0
    assert metrics["human_approval_compliance"] == 1.0
    assert metrics["is_synthetic"] is True
    assert metrics["is_simulated"] is True
    assert metrics["enforcement_executed"] is False


def test_compute_evaluation_metrics_rejects_empty():
    with pytest.raises(ValueError):
        compute_evaluation_metrics([])


def test_integration_contracts_block_false_live_enforcement_claims():
    contracts = list_integration_contracts()
    assert len(contracts) == 3
    assert all(c["is_simulated"] is True and c["enforcement_enabled"] is False for c in contracts)

    sim_contract = next(c for c in BUILTIN_INTEGRATION_CONTRACTS if c.contract_id == "response.simulation_ledger")
    sim_contract.validate_outcome(is_simulated=True, enforcement_executed=False)

    with pytest.raises(SimulationInvariantViolationError):
        sim_contract.validate_outcome(is_simulated=True, enforcement_executed=True)

    with pytest.raises(SimulationInvariantViolationError):
        sim_contract.validate_outcome(is_simulated=False, enforcement_executed=False)


@pytest.mark.asyncio
async def test_evaluation_persistence_audit_event_and_tenant_isolation():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        t1, t2 = uuid4(), uuid4()
        async with sf() as session:
            session.add(Tenant(id=str(t1), name=f"v-t1-{t1.hex[:6]}"))
            session.add(Tenant(id=str(t2), name=f"v-t2-{t2.hex[:6]}"))
            await session.commit()

        async with sf() as session:
            run = await run_and_persist_evaluation(session, tenant_id=t1, actor="evaluator-1")
            await session.commit()
        assert run["metrics"]["is_synthetic"] is True
        assert run["metrics"]["enforcement_executed"] is False

        async with sf() as session:
            t1_runs = await list_evaluations(session, tenant_id=t1)
            t2_runs = await list_evaluations(session, tenant_id=t2)
            assert len(t1_runs) == 1
            assert t2_runs == []
            evs = (
                await session.execute(
                    select(ExecutionEventRow).where(
                        ExecutionEventRow.tenant_id == t1,
                        ExecutionEventRow.action == "governance.evaluation_completed",
                    )
                )
            ).scalars().all()
            assert len(evs) == 1
            assert evs[0].payload["enforcement_executed"] is False
    finally:
        await engine.dispose()
