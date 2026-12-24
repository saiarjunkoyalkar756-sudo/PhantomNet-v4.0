"""Phase X tests: Autonomous Investigation Workspace (simulation-only, evidence-first)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.runtime.investigation import (
    InvestigationError,
    add_investigation_entry,
    create_investigation,
    get_investigation,
    list_investigations,
    transition_investigation_status,
)
from backend_api.shared.database import Base, Tenant


async def _make_sf():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest.mark.asyncio
async def test_investigation_lifecycle_fact_hypothesis_separation_and_isolation():
    engine, sf = await _make_sf()
    try:
        t1, t2 = uuid4(), uuid4()
        async with sf() as db:
            db.add(Tenant(id=str(t1), name=f"x-t1-{t1.hex[:6]}"))
            db.add(Tenant(id=str(t2), name=f"x-t2-{t2.hex[:6]}"))
            await db.commit()

        async with sf() as db:
            inv = await create_investigation(
                db,
                tenant_id=t1,
                title="Synthetic burst investigation",
                summary="Investigating repeated synthetic egress events.",
                severity="high",
                trace_id="trc_inv_x1",
                evidence_refs=["ev-101"],
                actor="analyst-1",
            )
            assert inv["is_synthetic"] is True
            assert inv["simulation_only"] is True
            assert inv["enforcement_executed"] is False
            assert inv["status"] == "open"

            # Add verified fact & AI hypothesis separately
            await add_investigation_entry(
                db,
                tenant_id=t1,
                investigation_id=inv["investigation_id"],
                kind="verified_fact",
                statement="3 synthetic events matched det-freq-burst.",
                confidence=1.0,
                evidence_refs=["ev-102"],
                provenance="telemetry_ledger",
                actor="analyst-1",
            )
            await add_investigation_entry(
                db,
                tenant_id=t1,
                investigation_id=inv["investigation_id"],
                kind="ai_hypothesis",
                statement="Could be scheduled batch job or retry storm.",
                confidence=0.62,
                uncertainty="Missing synthetic schedule baseline.",
                provenance="investigation_agent",
                actor="investigation",
            )

            # Invalid confidence rejected
            with pytest.raises(InvestigationError):
                await add_investigation_entry(
                    db,
                    tenant_id=t1,
                    investigation_id=inv["investigation_id"],
                    kind="ai_hypothesis",
                    statement="Bad confidence",
                    confidence=1.5,
                )

            # Status transition & archived finality
            updated = await transition_investigation_status(
                db,
                tenant_id=t1,
                investigation_id=inv["investigation_id"],
                new_status="in_review",
                actor="analyst-1",
            )
            assert updated["status"] == "in_review"
            await transition_investigation_status(
                db,
                tenant_id=t1,
                investigation_id=inv["investigation_id"],
                new_status="archived",
                actor="analyst-1",
            )
            with pytest.raises(InvestigationError):
                await transition_investigation_status(
                    db,
                    tenant_id=t1,
                    investigation_id=inv["investigation_id"],
                    new_status="open",
                )
            await db.commit()

        async with sf() as db:
            detail = await get_investigation(db, tenant_id=t1, investigation_id=inv["investigation_id"])
            assert len(detail["verified_facts"]) == 1
            assert len(detail["ai_hypotheses"]) == 1
            assert set(detail["evidence_refs"]) == {"ev-101", "ev-102"}
            assert len(detail["timeline"]) >= 4

            # Tenant isolation
            assert await list_investigations(db, tenant_id=t2) == []
            with pytest.raises(LookupError):
                await get_investigation(db, tenant_id=t2, investigation_id=inv["investigation_id"])
    finally:
        await engine.dispose()
