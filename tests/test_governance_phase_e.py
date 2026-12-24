"""Phase E tests: Decision Governance, policy engine, approval lifecycle, simulation & tenant isolation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.gateway_service.governance_routes import router as governance_router
from backend_api.governance.models import InvalidDecisionTransitionError, validate_decision_transition
from backend_api.governance.policy import evaluate_decision_policy
from backend_api.governance.simulator import run_simulated_response
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.shared.database import Base, ExecutionEventRow, Tenant, get_db


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def test_policy_engine_and_state_machine_and_simulator():
    # High-impact without evidence is denied
    denied = evaluate_decision_policy(
        category="simulated_containment", confidence=0.95, evidence_refs=[], is_synthetic=True
    )
    assert denied.result == "denied"
    assert denied.risk_classification == "high"

    # High-impact with evidence requires human approval
    req = evaluate_decision_policy(
        category="simulated_containment",
        confidence=0.92,
        evidence_refs=["classification:cls-1"],
        is_synthetic=True,
    )
    assert req.result == "require_approval"

    # Low-impact high-confidence is eligible for ack
    ok = evaluate_decision_policy(
        category="pattern_acknowledgement",
        confidence=0.9,
        evidence_refs=["synthetic_event:syn-1"],
        is_synthetic=True,
    )
    assert ok.result == "eligible_auto_ack"

    # Invalid transitions rejected
    with pytest.raises(InvalidDecisionTransitionError):
        validate_decision_transition("proposed", "simulated")
    with pytest.raises(InvalidDecisionTransitionError):
        validate_decision_transition("rejected", "approved")

    # Simulator always marks is_simulated=True
    sim = run_simulated_response(category="simulated_containment", title="Test", evidence_count=2)
    assert sim.is_simulated is True
    assert sim.outcome == "simulated_containment_recorded"
    assert sim.metadata["enforcement_executed"] is False


@pytest.mark.asyncio
async def test_governance_api_lifecycle_self_approval_conflict_expiry_and_isolation(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'gov_e.db'}", echo=False)
    event.listen(engine.sync_engine, "connect", _enable_sqlite_fk)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    t1, t2 = uuid4(), uuid4()
    async with factory() as session:
        session.add(Tenant(id=t1, name=f"t1-{t1.hex[:6]}"))
        session.add(Tenant(id=t2, name=f"t2-{t2.hex[:6]}"))
        await session.commit()

    app = FastAPI()
    app.include_router(governance_router)

    async def override_get_db():
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    current = {"user": SimpleNamespace(id=None, tenant_id=t1, role="analyst", username="agent-proposer")}
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: current["user"]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Agent proposes high-impact simulated containment with evidence
        created = await client.post(
            "/api/platform/decisions",
            json={
                "title": "Contain repeated synthetic client",
                "description": "Based on deterministic synthetic rule match.",
                "category": "simulated_containment",
                "evidence_refs": ["classification:cls-1", "synthetic_event:syn-rep-1"],
                "confidence": 0.85,
                "is_synthetic": True,
                "proposed_by_agent": True,
            },
        )
        assert created.status_code == 201
        dec_id = created.json()["data"]["decision_id"]

        # 2. Cannot simulate before approval
        assert (await client.post(f"/api/platform/decisions/{dec_id}/simulate")).status_code == 409

        # 3. Policy evaluation moves to awaiting_approval
        ev = await client.post(f"/api/platform/decisions/{dec_id}/evaluate")
        assert ev.status_code == 200
        assert ev.json()["data"]["status"] == "awaiting_approval"
        ver = ev.json()["data"]["version"]

        # 4. Self-approval by proposing agent is forbidden (403)
        self_app = await client.post(
            f"/api/platform/decisions/{dec_id}/approve",
            json={"comment": "self-approve", "expected_version": ver},
        )
        assert self_app.status_code == 403

        # 5. Clarification stays awaiting_approval and increments version
        current["user"] = SimpleNamespace(id=None, tenant_id=t1, role="analyst", username="reviewer-1")
        clar = await client.post(
            f"/api/platform/decisions/{dec_id}/clarify",
            json={"comment": "Please confirm synthetic fixture origin.", "expected_version": ver},
        )
        assert clar.status_code == 200
        assert clar.json()["data"]["status"] == "awaiting_approval"
        new_ver = clar.json()["data"]["version"]
        assert new_ver == ver + 1

        # 6. Stale version approval rejected (409 conflict)
        stale = await client.post(
            f"/api/platform/decisions/{dec_id}/approve",
            json={"comment": "stale", "expected_version": ver},
        )
        assert stale.status_code == 409

        # 7. Valid human approval succeeds; duplicate approval returns 409
        ok_app = await client.post(
            f"/api/platform/decisions/{dec_id}/approve",
            json={"comment": "Approved for simulation only.", "expected_version": new_ver},
        )
        assert ok_app.status_code == 200
        assert ok_app.json()["data"]["status"] == "approved"

        dup_app = await client.post(
            f"/api/platform/decisions/{dec_id}/approve",
            json={"comment": "duplicate"},
        )
        assert dup_app.status_code == 409

        # 8. Simulate outcome (is_simulated=True)
        sim = await client.post(f"/api/platform/decisions/{dec_id}/simulate")
        assert sim.status_code == 200
        assert sim.json()["data"]["status"] == "simulated"
        assert sim.json()["data"]["simulation"]["is_simulated"] is True

        # 9. Expired decision cannot be approved
        exp_ts = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        exp_dec = await client.post(
            "/api/platform/decisions",
            json={
                "title": "Expired proposal",
                "category": "traffic_review",
                "evidence_refs": ["synthetic_event:syn-1"],
                "expires_at": exp_ts,
            },
        )
        exp_id = exp_dec.json()["data"]["decision_id"]
        exp_eval = await client.post(f"/api/platform/decisions/{exp_id}/evaluate")
        assert exp_eval.json()["data"]["status"] == "expired"

        # 10. Tenant isolation
        current["user"] = SimpleNamespace(id=None, tenant_id=t2, role="analyst", username="other-op")
        assert (await client.get("/api/platform/decisions/overview")).json()["data"]["total_decisions"] == 0
        assert (await client.get(f"/api/platform/decisions/{dec_id}")).status_code == 404

    async with factory() as session:
        evs = (
            await session.execute(
                select(ExecutionEventRow).where(
                    ExecutionEventRow.tenant_id == t1,
                    ExecutionEventRow.action.like("decision.%"),
                )
            )
        ).scalars().all()
        assert len(evs) >= 5

    await engine.dispose()
