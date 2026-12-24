"""Phase AM tests: unified multi-agent orchestration, shared context, handoffs, and QA gate."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.runtime.intelligence_engine import run_autonomous_intelligence_cycle
from backend_api.runtime.orchestration_contract import (
    SharedInvestigationContext,
    evaluate_qa_gate,
)
from backend_api.shared.database import Base, Tenant


async def _make_sf():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


def test_qa_gate_rejects_failed_stages_and_escalates_contradictions():
    ctx_fail = SharedInvestigationContext(
        investigation_id="inv-1",
        parent_task_id=str(uuid4()),
        tenant_id=str(uuid4()),
        scenario_id="scn-1",
        trace_id="trc_1",
        failed_stages=["evidence_correlation"],
    )
    res_fail = evaluate_qa_gate(
        ctx=ctx_fail,
        reasoning_metrics={"investigation_completeness": 0.5, "unsupported_conclusions": 1, "evidence_accuracy": 0.0},
    )
    assert res_fail["verdict"] == "reject"
    assert res_fail["can_self_approve"] is False
    assert "mandatory_stage_failed:evidence_correlation" in res_fail["rejection_reasons"]

    ctx_conflict = SharedInvestigationContext(
        investigation_id="inv-2",
        parent_task_id=str(uuid4()),
        tenant_id=str(uuid4()),
        scenario_id="scn-2",
        trace_id="trc_2",
        contradictions=[{"subject_key": "rule_x"}],
    )
    res_esc = evaluate_qa_gate(
        ctx=ctx_conflict,
        reasoning_metrics={"investigation_completeness": 1.0, "unsupported_conclusions": 0, "evidence_accuracy": 1.0},
    )
    assert res_esc["verdict"] == "escalate"
    assert res_esc["requires_human_approval"] is True


@pytest.mark.asyncio
async def test_phase_am_orchestrated_cycle_pass_and_reject_paths():
    engine, sf = await _make_sf()
    try:
        t1 = uuid4()
        async with sf() as db:
            db.add(Tenant(id=str(t1), name=f"am-t1-{t1.hex[:6]}"))
            await db.commit()

        async with sf() as db:
            # Evidence-backed run -> QA passes, still awaiting human approval
            ok_run = await run_autonomous_intelligence_cycle(
                db,
                tenant_id=t1,
                actor="am-tester",
                include_unsupported_hypothesis=False,
            )
            assert ok_run["qa_gate"]["verdict"] == "pass"
            assert ok_run["qa_gate"]["can_self_approve"] is False
            assert ok_run["handoff_count"] == 2
            assert ok_run["shared_context"]["handoff_count"] == 2
            assert ok_run["enforcement_executed"] is False

            # Unsupported hypothesis run -> QA rejects, never silently passes
            rej_run = await run_autonomous_intelligence_cycle(
                db,
                tenant_id=t1,
                actor="am-tester",
                include_unsupported_hypothesis=True,
            )
            assert rej_run["qa_gate"]["verdict"] == "reject"
            assert "unsupported_hypothesis_without_evidence" in rej_run["qa_gate"]["rejection_reasons"]
            assert rej_run["status"] == "awaiting_approval"
            await db.commit()
    finally:
        await engine.dispose()
