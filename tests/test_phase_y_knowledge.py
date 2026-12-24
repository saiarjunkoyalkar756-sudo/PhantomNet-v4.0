"""Phase Y tests: structured knowledge, versioning/supersession, conflicts, W/X integration, and safety."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.runtime.knowledge_service import (
    KNOWLEDGE_TYPES,
    KnowledgeError,
    create_knowledge_record,
    detect_knowledge_conflicts,
    record_investigation_lesson,
    retrieve_knowledge_for_investigation,
    search_knowledge_records,
    supersede_knowledge_record,
)
from backend_api.shared.database import Base, Tenant


async def _make_sf():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


def test_knowledge_types_cover_all_required_epistemic_categories():
    expected = {
        "verified_fact",
        "hypothesis",
        "observation",
        "lesson_learned",
        "investigation_summary",
        "recommendation",
        "policy_rule",
        "historical_decision",
        "superseded",
    }
    assert expected.issubset(KNOWLEDGE_TYPES)


@pytest.mark.asyncio
async def test_hypothesis_never_auto_verified_and_secret_redaction_works():
    engine, sf = await _make_sf()
    try:
        t1 = uuid4()
        async with sf() as db:
            db.add(Tenant(id=str(t1), name=f"y-t1-{t1.hex[:6]}"))
            await db.commit()

        async with sf() as db:
            with pytest.raises(KnowledgeError):
                await create_knowledge_record(
                    db,
                    tenant_id=t1,
                    title="Invalid verified hypothesis",
                    content="Trying to skip verification.",
                    knowledge_type="hypothesis",
                    verification_status="verified",
                )

            with pytest.raises(KnowledgeError):
                await create_knowledge_record(
                    db,
                    tenant_id=t1,
                    title="Bad confidence",
                    content="Out of bounds",
                    knowledge_type="observation",
                    confidence=2.0,
                )

            rec = await create_knowledge_record(
                db,
                tenant_id=t1,
                title="Agent hypothesis with secret",
                content="Observed token sk-test-secret-1234567890abcdef in synthetic payload.",
                knowledge_type="hypothesis",
                confidence=0.55,
                provenance="investigation_agent",
            )
            await db.commit()
            assert rec["verification_status"] == "unverified"
            assert rec["semantic_vector_enabled"] is False
            assert rec["retrieval_mode"] == "hybrid_keyword_tag_recency_confidence_provenance"
            assert "sk-test-secret" not in rec["content"]
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_supersession_lineage_conflicts_roles_and_investigation_integration():
    engine, sf = await _make_sf()
    try:
        t1, t2 = uuid4(), uuid4()
        async with sf() as db:
            db.add(Tenant(id=str(t1), name=f"y-lin1-{t1.hex[:6]}"))
            db.add(Tenant(id=str(t2), name=f"y-lin2-{t2.hex[:6]}"))
            await db.commit()

        async with sf() as db:
            v1 = await create_knowledge_record(
                db,
                tenant_id=t1,
                title="Egress policy state",
                content="Synthetic egress rule is enabled for batch jobs.",
                knowledge_type="verified_fact",
                subject_key="egress_rule_1",
                evidence_refs=["ev-1"],
                provenance="policy_ledger",
            )
            # Conflicting opposing polarity on same subject_key
            await create_knowledge_record(
                db,
                tenant_id=t1,
                title="Egress policy contradiction",
                content="Synthetic egress rule is disabled for batch jobs.",
                knowledge_type="hypothesis",
                subject_key="egress_rule_1",
                provenance="investigation_agent",
            )
            conflicts = await detect_knowledge_conflicts(db, tenant_id=t1)
            assert len(conflicts) == 1
            assert conflicts[0]["subject_key"] == "egress_rule_1"
            assert conflicts[0]["reason"] == "opposing_polarity"

            # Role-based access: evidence role cannot see hypothesis records
            ev_results = await search_knowledge_records(db, tenant_id=t1, role_key="evidence")
            assert all(r["knowledge_type"] in {"verified_fact", "observation", "investigation_summary"} for r in ev_results)

            # Supersession preserves v1 and evidence_refs
            sup = await supersede_knowledge_record(
                db,
                tenant_id=t1,
                knowledge_id=v1["knowledge_id"],
                title="Egress policy state v2",
                content="Synthetic egress rule confirmed enabled with audit note.",
                evidence_refs=["ev-2"],
                actor="operator-1",
            )
            assert sup["superseded"]["lifecycle_state"] == "superseded"
            assert sup["superseded"]["superseded_by_id"] == sup["current"]["knowledge_id"]
            assert sup["current"]["version"] == 2
            assert set(sup["current"]["evidence_refs"]) == {"ev-1", "ev-2"}

            # Default search excludes superseded; include_superseded=True shows history
            active = await search_knowledge_records(db, tenant_id=t1, include_superseded=False)
            with_hist = await search_knowledge_records(db, tenant_id=t1, include_superseded=True)
            assert len(with_hist) == len(active) + 1

            # Investigation lesson integration & untrusted wrapper
            lesson = await record_investigation_lesson(
                db,
                tenant_id=t1,
                investigation_id="inv-phase-x-1",
                title="Check batch schedule before escalating",
                content="Verify synthetic batch schedule window first.",
                evidence_refs=["ev-3"],
                trace_id="trc_y_1",
            )
            assert lesson["knowledge_type"] == "lesson_learned"
            assert lesson["investigation_id"] == "inv-phase-x-1"

            inv_ctx = await retrieve_knowledge_for_investigation(
                db,
                tenant_id=t1,
                investigation_id="inv-phase-x-1",
                query="egress",
            )
            assert len(inv_ctx["linked"]) == 1
            assert inv_ctx["semantic_vector_enabled"] is False
            assert "<untrusted_memory_data>" in inv_ctx["untrusted_context_preview"]

            # Tenant isolation
            assert await search_knowledge_records(db, tenant_id=t2, include_superseded=True) == []
            assert await detect_knowledge_conflicts(db, tenant_id=t2) == []
            await db.commit()
    finally:
        await engine.dispose()
