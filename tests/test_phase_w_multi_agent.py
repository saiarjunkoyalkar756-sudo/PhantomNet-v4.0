"""Phase W tests: Multi-agent role registry, controlled delegation, governance & messaging."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.runtime.multi_agent import (
    BUILTIN_AGENT_ROLES,
    DelegationBudgetError,
    DelegationCycleError,
    DelegationForbiddenError,
    DelegationPolicy,
    MultiAgentError,
    cancel_delegation_tree,
    delegate_task,
    list_agent_messages,
    list_agent_roles,
    list_delegations,
    register_agent_role,
    send_agent_message,
)
from backend_api.shared.database import Base, ExecutionEventRow, TaskSessionRow, Tenant


async def _make_session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


def test_builtin_specialized_roles_cover_all_required_roles():
    keys = {r.role_key for r in BUILTIN_AGENT_ROLES}
    expected = {
        "orchestrator",
        "planner",
        "intelligence",
        "investigation",
        "evidence",
        "risk_analysis",
        "policy_evaluation",
        "recovery_planning",
        "knowledge_management",
        "quality_assurance",
        "reporting",
    }
    assert expected.issubset(keys)
    assert all(r.simulation_only is True and r.can_self_approve is False for r in BUILTIN_AGENT_ROLES)


@pytest.mark.asyncio
async def test_role_registration_validation_and_tenant_isolation():
    engine, sf = await _make_session_factory()
    try:
        t1, t2 = uuid4(), uuid4()
        async with sf() as db:
            db.add(Tenant(id=str(t1), name=f"w-t1-{t1.hex[:6]}"))
            db.add(Tenant(id=str(t2), name=f"w-t2-{t2.hex[:6]}"))
            await db.commit()

        async with sf() as db:
            with pytest.raises(MultiAgentError):
                await register_agent_role(
                    db,
                    tenant_id=t1,
                    role_key="orchestrator",
                    name="Override",
                    description="Should fail",
                    capabilities=[],
                )

            created = await register_agent_role(
                db,
                tenant_id=t1,
                role_key="compliance_analyst",
                name="Compliance Analyst",
                description="Reviews synthetic compliance evidence.",
                capabilities=["compliance:review"],
                allowed_delegate_roles=["reporting"],
                version="1.2.0",
                actor="operator-1",
            )
            await db.commit()
            assert created["role_key"] == "compliance_analyst"
            assert created["can_self_approve"] is False
            assert created["simulation_only"] is True

        async with sf() as db:
            t1_keys = {r["role_key"] for r in await list_agent_roles(db, tenant_id=t1)}
            t2_keys = {r["role_key"] for r in await list_agent_roles(db, tenant_id=t2)}
            assert "compliance_analyst" in t1_keys
            assert "compliance_analyst" not in t2_keys
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_controlled_delegation_guards_idempotency_and_cancellation():
    engine, sf = await _make_session_factory()
    try:
        t1, t2 = uuid4(), uuid4()
        root_id = uuid4()
        async with sf() as db:
            db.add(Tenant(id=str(t1), name=f"w-del1-{t1.hex[:6]}"))
            db.add(Tenant(id=str(t2), name=f"w-del2-{t2.hex[:6]}"))
            db.add(
                TaskSessionRow(
                    id=root_id,
                    tenant_id=t1,
                    title="Root synthetic orchestration",
                    status="running",
                    agent_key="orchestrator",
                    checkpoint={"trace_id": "trc_root_123", "budget": {"max_tokens": 5000, "max_duration_sec": 180}},
                )
            )
            await db.commit()

        async with sf() as db:
            # Cross-tenant lookup must fail
            with pytest.raises(LookupError):
                await delegate_task(
                    db,
                    tenant_id=t2,
                    parent_task_id=root_id,
                    from_role="orchestrator",
                    to_role="planner",
                    goal="Unauthorized tenant access",
                )

            # Unauthorized edge must fail (knowledge_management cannot delegate)
            with pytest.raises(DelegationForbiddenError):
                await delegate_task(
                    db,
                    tenant_id=t1,
                    parent_task_id=root_id,
                    from_role="knowledge_management",
                    to_role="reporting",
                    goal="Disallowed edge",
                )

            # Valid delegation with idempotency key and budget clamping
            d1 = await delegate_task(
                db,
                tenant_id=t1,
                parent_task_id=root_id,
                from_role="orchestrator",
                to_role="investigation",
                goal="Investigate synthetic burst",
                idempotency_key="idem-inv-1",
                requested_budget={"max_tokens": 99999, "max_duration_sec": 9999},
                policy=DelegationPolicy(max_depth=2, max_children_per_parent=2, max_tokens_per_child=3000, max_duration_sec=90),
            )
            d1_dup = await delegate_task(
                db,
                tenant_id=t1,
                parent_task_id=root_id,
                from_role="orchestrator",
                to_role="investigation",
                goal="Investigate synthetic burst",
                idempotency_key="idem-inv-1",
            )
            assert d1["deduplicated"] is False
            assert d1_dup["deduplicated"] is True
            assert d1["child_task_id"] == d1_dup["child_task_id"]
            assert d1["trace_id"] == "trc_root_123"
            assert d1["budget"]["max_tokens"] == 3000
            assert d1["budget"]["max_duration_sec"] == 90

            # Depth 2 valid delegation
            child_uuid = uuid4() if False else __import__("uuid").UUID(d1["child_task_id"])
            d2 = await delegate_task(
                db,
                tenant_id=t1,
                parent_task_id=child_uuid,
                from_role="investigation",
                to_role="evidence",
                goal="Verify evidence provenance",
                policy=DelegationPolicy(max_depth=2),
            )
            assert d2["depth"] == 2
            assert d2["trace_id"] == "trc_root_123"

            # Depth 3 blocked
            grandchild_uuid = __import__("uuid").UUID(d2["child_task_id"])
            with pytest.raises(DelegationBudgetError):
                await delegate_task(
                    db,
                    tenant_id=t1,
                    parent_task_id=grandchild_uuid,
                    from_role="evidence",
                    to_role="knowledge_management",
                    goal="Exceed depth",
                    policy=DelegationPolicy(max_depth=2),
                )

            # Test explicit cycle block using custom role pointing back to orchestrator
            await register_agent_role(
                db,
                tenant_id=t1,
                role_key="loop_a",
                name="Loop A",
                description="Test loop guard",
                capabilities=[],
                allowed_delegate_roles=["orchestrator"],
            )
            with pytest.raises(DelegationCycleError):
                await delegate_task(
                    db,
                    tenant_id=t1,
                    parent_task_id=root_id,
                    from_role="loop_a",
                    to_role="orchestrator",
                    goal="Back to orchestrator",
                    policy=DelegationPolicy(max_depth=4),
                )

            # Cancellation propagates to root + child + grandchild
            cancel_res = await cancel_delegation_tree(
                db,
                tenant_id=t1,
                root_task_id=root_id,
                reason="Operator aborted synthetic run",
                actor="operator-1",
            )
            await db.commit()
            assert cancel_res["cancelled_count"] == 3

            t1_dels = await list_delegations(db, tenant_id=t1)
            t2_dels = await list_delegations(db, tenant_id=t2)
            assert len(t1_dels) == 2
            assert all(d["status"] == "cancelled" for d in t1_dels)
            assert t2_dels == []

            events = (
                await db.execute(
                    select(ExecutionEventRow).where(
                        ExecutionEventRow.tenant_id == t1,
                        ExecutionEventRow.action == "multi_agent.delegation_cancelled",
                    )
                )
            ).scalars().all()
            assert len(events) == 3
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_agent_messages_scrub_secrets_and_block_recursive_hops():
    engine, sf = await _make_session_factory()
    try:
        t1, t2 = uuid4(), uuid4()
        task_id = uuid4()
        async with sf() as db:
            db.add(Tenant(id=str(t1), name=f"w-msg1-{t1.hex[:6]}"))
            db.add(Tenant(id=str(t2), name=f"w-msg2-{t2.hex[:6]}"))
            db.add(
                TaskSessionRow(
                    id=task_id,
                    tenant_id=t1,
                    title="Message trace test",
                    status="running",
                    agent_key="investigation",
                    checkpoint={"trace_id": "trc_msg_999"},
                )
            )
            await db.commit()

        async with sf() as db:
            msg = await send_agent_message(
                db,
                tenant_id=t1,
                task_id=task_id,
                sender_role="investigation",
                recipient_role="evidence",
                message_type="finding",
                payload={"summary": "Checked evidence", "api_key": "sk-secret-value-12345"},
                hop_count=1,
            )
            await db.commit()
            assert msg["trace_id"] == "trc_msg_999"
            assert msg["payload"]["api_key"] == "[REDACTED]"

            with pytest.raises(DelegationCycleError):
                await send_agent_message(
                    db,
                    tenant_id=t1,
                    task_id=task_id,
                    sender_role="evidence",
                    recipient_role="investigation",
                    message_type="request",
                    payload={"loop": True},
                    hop_count=9,
                    max_hops=8,
                )

            assert len(await list_agent_messages(db, tenant_id=t1, task_id=task_id)) == 1
            assert await list_agent_messages(db, tenant_id=t2, task_id=task_id) == []
    finally:
        await engine.dispose()
