"""PhantomNet V2.4 dedicated investigation repository, schema separation, O(1) orchestration, and portability tests."""

from __future__ import annotations

from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.correlation_engine.telemetry_replication import (
    DisabledTelemetryReplicationTransport,
    KafkaTelemetryReplicationTransport,
)
from backend_api.gateway_service import traffic_intel_routes
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.runtime.investigation_repository import (
    InvestigationAnalystNoteRow,
    InvestigationCopilotDecisionRow,
    InvestigationLifecycleEventRow,
    InvestigationReportRow,
    InvestigationRepository,
    V06_REPORT_SCOPE,
    V12_ANALYST_NOTE_SCOPE,
    V13_LIFECYCLE_SCOPE,
    V14_COPILOT_DECISION_SCOPE,
)
from backend_api.runtime.v06_decision_quality import (
    build_intelligence_memory_matches,
    get_lifecycle_state,
    get_orchestration_overview,
    get_v06_report,
    list_analyst_notes,
    list_copilot_decisions,
    list_v06_reports,
    record_analyst_note,
    record_copilot_decision,
    record_lifecycle_transition,
    run_v06_decision_quality,
)
from backend_api.shared.database import Base, GraphNodeRow, get_db
from backend_api.soar_engine.aws_security_group_adapter import AwsSecurityGroupContainmentAdapter
from backend_api.soar_engine.endpoint_containment_adapter import EndpointContainmentAdapter
from backend_api.soar_engine.wazuh_active_response_adapter import WazuhActiveResponseContainmentAdapter
from backend_api.traffic_intel.models import NormalizedTrafficEvent
from backend_api.traffic_intel.network_intelligence import NETWORK_SPECIALIST_AGENTS


def _forbid_live(*_args, **_kwargs):
    raise AssertionError("Live adapter must never be called during V2.4 tests.")


async def _forbid_live_async(*_args, **_kwargs):
    raise AssertionError("Live transport must never be called during V2.4 tests.")


def _install_live_spies(stack: ExitStack) -> list[MagicMock]:
    return [
        stack.enter_context(patch.object(EndpointContainmentAdapter, "execute", side_effect=_forbid_live)),
        stack.enter_context(patch.object(AwsSecurityGroupContainmentAdapter, "execute", side_effect=_forbid_live)),
        stack.enter_context(patch.object(WazuhActiveResponseContainmentAdapter, "execute", side_effect=_forbid_live)),
        stack.enter_context(patch.object(KafkaTelemetryReplicationTransport, "deliver", side_effect=_forbid_live_async)),
        stack.enter_context(patch.object(DisabledTelemetryReplicationTransport, "deliver", side_effect=_forbid_live_async)),
    ]


def _assert_zero_live_calls(spies: list[MagicMock]) -> None:
    for spy in spies:
        assert spy.call_count == 0


def _user(name: str, tid):
    return SimpleNamespace(
        id=uuid4(),
        username=name,
        email=f"{name}@example.invalid",
        tenant_id=tid,
        role="admin",
        is_active=True,
        permissions=["alerts:read", "cases:write", "admin"],
    )


def _make_app(sf, user_holder: dict):
    app = FastAPI()
    app.include_router(traffic_intel_routes.router)

    async def _db():
        async with sf() as db:
            yield db

    async def _usr():
        return user_holder["user"]

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = _usr
    return app


def _sample_events(tid, prefix: str = "ev") -> list[NormalizedTrafficEvent]:
    return [
        NormalizedTrafficEvent(
            event_id=f"{prefix}-{i}",
            tenant_id=tid,
            timestamp=f"2026-12-26T15:00:0{i}Z",
            source_id="203.0.113.99",
            destination_id="host-v24",
            protocol_label="TCP",
            event_category="connection",
            direction="inbound",
            metadata={"outcome": "ssh_auth_failed", "dest_port": 22},
            is_synthetic=True,
            provenance="offline_replay:auth",
            scenario="v24_repo",
        )
        for i in range(6)
    ] + [
        NormalizedTrafficEvent(
            event_id=f"{prefix}-zeek",
            tenant_id=tid,
            timestamp="2026-12-26T15:00:10Z",
            source_id="203.0.113.99",
            destination_id="host-v24",
            protocol_label="TCP",
            event_category="connection",
            direction="inbound",
            metadata={"service": "ssh", "dest_port": 22},
            is_synthetic=True,
            provenance="offline_replay:zeek",
            scenario="v24_repo",
        )
    ]


@pytest.mark.asyncio
async def test_dedicated_tables_schema_separation_9_agents_and_safety(tmp_path: Path) -> None:
    db_file = tmp_path / "v24_schema_sep.sqlite"
    eng = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", future=True)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)
    tid = uuid4()

    try:
        with ExitStack() as stack:
            spies = _install_live_spies(stack)
            async with sf() as db:
                rpt = await run_v06_decision_quality(db, tenant_id=tid, events=_sample_events(tid))

                # Exact 9 specialist agents, use_llm disabled, safety invariants intact
                expected_agents = {a.role_key for a in NETWORK_SPECIALIST_AGENTS}
                assert len(expected_agents) == 9
                assert rpt["agent_count"] == 9
                assert set(rpt["agent_contributions"].keys()) == expected_agents
                assert rpt["agent_contributions"]["network_qa"]["execution_mode"] == "deterministic_rule"
                assert rpt["enforcement_enabled"] is False
                assert rpt["enforcement_executed"] is False
                assert rpt["is_simulated"] is True
                assert rpt["can_self_approve"] is False

                # Zero GraphNodeRow rows under V0.6/V1.2/V1.3/V1.4 scopes
                legacy_scope_count = (
                    await db.execute(
                        select(func.count(GraphNodeRow.id)).where(
                            GraphNodeRow.graph_scope.in_([
                                V06_REPORT_SCOPE,
                                V12_ANALYST_NOTE_SCOPE,
                                V13_LIFECYCLE_SCOPE,
                                V14_COPILOT_DECISION_SCOPE,
                            ])
                        )
                    )
                ).scalar_one()
                assert legacy_scope_count == 0

                graph_count_before_workflow = (
                    await db.execute(select(func.count(GraphNodeRow.id)))
                ).scalar_one()

                await record_analyst_note(
                    db,
                    tenant_id=tid,
                    report_id=rpt["report_id"],
                    actor="analyst-a",
                    note="Verified offline SSH sequence",
                    review_status="verified_offline",
                )
                await record_lifecycle_transition(
                    db,
                    tenant_id=tid,
                    report_id=rpt["report_id"],
                    actor="analyst-a",
                    to_state="investigating",
                    reason="Initial triage",
                    owner="tier2-a",
                )
                await record_copilot_decision(
                    db,
                    tenant_id=tid,
                    report_id=rpt["report_id"],
                    actor="analyst-a",
                    step_id="rec-verify-evidence",
                    decision="accepted",
                    rationale="Checked refs",
                )

                graph_count_after_workflow = (
                    await db.execute(select(func.count(GraphNodeRow.id)))
                ).scalar_one()
                assert graph_count_after_workflow == graph_count_before_workflow

                # Verify all 4 dedicated tables received exact rows
                assert (await db.execute(select(func.count(InvestigationReportRow.id)))).scalar_one() == 1
                assert (await db.execute(select(func.count(InvestigationAnalystNoteRow.id)))).scalar_one() == 1
                assert (await db.execute(select(func.count(InvestigationLifecycleEventRow.id)))).scalar_one() == 1
                assert (await db.execute(select(func.count(InvestigationCopilotDecisionRow.id)))).scalar_one() == 1
            _assert_zero_live_calls(spies)
    finally:
        await eng.dispose()


@pytest.mark.asyncio
async def test_strict_tenant_isolation_across_all_4_tables_and_endpoints(tmp_path: Path) -> None:
    db_file = tmp_path / "v24_tenant_iso.sqlite"
    eng = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", future=True)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)
    tid_a, tid_b = uuid4(), uuid4()
    holder = {"user": _user("tenant-a", tid_a)}

    try:
        with ExitStack() as stack:
            spies = _install_live_spies(stack)
            async with sf() as db:
                rpt_a = await run_v06_decision_quality(db, tenant_id=tid_a, events=_sample_events(tid_a, "ta"))
                rpt_a2 = await run_v06_decision_quality(db, tenant_id=tid_a, events=_sample_events(tid_a, "ta2"))
                rpt_b = await run_v06_decision_quality(db, tenant_id=tid_b, events=_sample_events(tid_b, "tb"))

                await record_analyst_note(
                    db, tenant_id=tid_a, report_id=rpt_a["report_id"], actor="a", note="A note", review_status="needs_review"
                )
                await record_lifecycle_transition(
                    db, tenant_id=tid_a, report_id=rpt_a["report_id"], actor="a", to_state="investigating", reason="A triage"
                )
                await record_copilot_decision(
                    db, tenant_id=tid_a, report_id=rpt_a["report_id"], actor="a", step_id="rec-verify-evidence", decision="accepted"
                )

                # Repository-level isolation
                assert await get_v06_report(db, tenant_id=tid_b, report_id=rpt_a["report_id"]) is None
                assert [r["report_id"] for r in await list_v06_reports(db, tenant_id=tid_b)] == [rpt_b["report_id"]]
                with pytest.raises(LookupError):
                    await list_analyst_notes(db, tenant_id=tid_b, report_id=rpt_a["report_id"])
                with pytest.raises(LookupError):
                    await get_lifecycle_state(db, tenant_id=tid_b, report_id=rpt_a["report_id"])
                with pytest.raises(LookupError):
                    await list_copilot_decisions(db, tenant_id=tid_b, report_id=rpt_a["report_id"])
                with pytest.raises(LookupError):
                    await build_intelligence_memory_matches(db, tenant_id=tid_b, report_id=rpt_a["report_id"])

                orch_b = await get_orchestration_overview(db, tenant_id=tid_b)
                assert orch_b["total_investigations"] == 1
                assert orch_b["prioritized_queue"][0]["report_id"] == rpt_b["report_id"]

            # API endpoint isolation (Tenant B cannot view or mutate Tenant A's report/notes/lifecycle/copilot)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=_make_app(sf, holder)),
                base_url="http://v24-iso.test",
            ) as client:
                holder["user"] = _user("tenant-b", tid_b)
                aid = rpt_a["report_id"]
                assert (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{aid}")).status_code == 404
                assert (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{aid}/notes")).status_code == 404
                assert (
                    await client.post(
                        f"/api/platform/traffic-intelligence/v06/reports/{aid}/notes",
                        json={"note": "cross tenant", "review_status": "needs_review"},
                    )
                ).status_code == 404
                assert (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{aid}/lifecycle")).status_code == 404
                assert (
                    await client.post(
                        f"/api/platform/traffic-intelligence/v06/reports/{aid}/lifecycle",
                        json={"to_state": "investigating", "reason": "cross tenant"},
                    )
                ).status_code == 404
                assert (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{aid}/copilot")).status_code == 404
                assert (
                    await client.post(
                        f"/api/platform/traffic-intelligence/v06/reports/{aid}/copilot/decisions",
                        json={"step_id": "rec-verify-evidence", "decision": "accepted"},
                    )
                ).status_code == 404
                assert (await client.get(f"/api/platform/traffic-intelligence/v06/reports/{aid}/memory")).status_code == 404

                # Tenant A sees its 2 reports; Tenant B sees only its 1 report
                list_b = (await client.get("/api/platform/traffic-intelligence/v06/reports")).json()["data"]["items"]
                assert [x["report_id"] for x in list_b] == [rpt_b["report_id"]]

                holder["user"] = _user("tenant-a", tid_a)
                list_a = (await client.get("/api/platform/traffic-intelligence/v06/reports")).json()["data"]["items"]
                assert {x["report_id"] for x in list_a} == {rpt_a["report_id"], rpt_a2["report_id"]}
            _assert_zero_live_calls(spies)
    finally:
        await eng.dispose()


@pytest.mark.asyncio
async def test_lifecycle_events_append_only_enforcement(tmp_path: Path) -> None:
    db_file = tmp_path / "v24_append_only.sqlite"
    eng = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", future=True)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)
    tid = uuid4()
    repo = InvestigationRepository()

    # Repository surface exposes no update/delete methods for lifecycle events
    assert not hasattr(repo, "update_lifecycle_event")
    assert not hasattr(repo, "delete_lifecycle_event")

    try:
        async with sf() as db:
            rpt = await run_v06_decision_quality(db, tenant_id=tid, events=_sample_events(tid))
            rid = rpt["report_id"]
            await record_lifecycle_transition(
                db, tenant_id=tid, report_id=rid, actor="a1", to_state="investigating", reason="Step 1"
            )

            # Duplicate (tenant_id, report_id, seq=1) rejected by DB unique constraint
            with pytest.raises(IntegrityError):
                await repo.append_lifecycle_event(
                    db,
                    tenant_id=tid,
                    record={
                        "decision_id": "dec-dup-seq",
                        "report_id": rid,
                        "investigation_id": rpt["investigation_id"],
                        "seq": 1,
                        "from_state": "open",
                        "to_state": "reviewed",
                        "review_outcome": "confirmed",
                        "owner": None,
                        "actor": "a1",
                        "reason": "Duplicate seq",
                        "closure_summary": None,
                        "is_reopen": False,
                        "created_at": "2026-12-26T15:01:00Z",
                    },
                )
                await db.flush()
            await db.rollback()

            # Direct ORM UPDATE and DELETE blocked by SQLAlchemy event listeners
            row = (
                await db.execute(
                    select(InvestigationLifecycleEventRow).where(
                        InvestigationLifecycleEventRow.tenant_id == str(tid),
                        InvestigationLifecycleEventRow.report_id == rid,
                        InvestigationLifecycleEventRow.seq == 1,
                    )
                )
            ).scalar_one()

            row.reason = "Tampered reason"
            with pytest.raises(RuntimeError, match="append-only"):
                await db.flush()
            await db.rollback()

            row_for_del = (
                await db.execute(
                    select(InvestigationLifecycleEventRow).where(
                        InvestigationLifecycleEventRow.tenant_id == str(tid),
                        InvestigationLifecycleEventRow.report_id == rid,
                        InvestigationLifecycleEventRow.seq == 1,
                    )
                )
            ).scalar_one()
            await db.delete(row_for_del)
            with pytest.raises(RuntimeError, match="append-only"):
                await db.flush()
            await db.rollback()
    finally:
        await eng.dispose()


@pytest.mark.asyncio
async def test_legacy_graph_node_fallback_dedupe_pagination_and_orchestration(tmp_path: Path) -> None:
    db_file = tmp_path / "v24_legacy_fallback.sqlite"
    eng = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", future=True)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)
    tid = uuid4()
    repo = InvestigationRepository()
    base_dt = datetime(2026, 12, 26, 10, 0, 0, tzinfo=timezone.utc)

    def _mk_payload(rid: str, dt: datetime, sev: str = "medium") -> dict:
        return {
            "engine_version": "0.6.0",
            "report_id": rid,
            "investigation_id": f"inv-{rid}",
            "created_at": dt.isoformat().replace("+00:00", "Z"),
            "agent_count": 9,
            "consensus": {"outcome": "accepted", "weighted_confidence": 0.8},
            "risk_intelligence": {"severity": sev, "risk_score": 50, "confidence": 0.8},
            "agent_disagreements": [],
            "is_simulated": True,
            "enforcement_enabled": False,
            "enforcement_executed": False,
            "can_self_approve": False,
        }

    try:
        async with sf() as db:
            await repo.ensure_tables(db)

            # Seed 3 legacy GraphNodeRow reports + 2 legacy lifecycle events
            leg_old = _mk_payload("rpt-leg-1", base_dt + timedelta(minutes=1), sev="low")
            leg_mid = _mk_payload("rpt-leg-2", base_dt + timedelta(minutes=3), sev="high")
            leg_dup = _mk_payload("rpt-shared", base_dt + timedelta(minutes=2), sev="medium")

            for payload, dt in [
                (leg_old, base_dt + timedelta(minutes=1)),
                (leg_dup, base_dt + timedelta(minutes=2)),
                (leg_mid, base_dt + timedelta(minutes=3)),
            ]:
                db.add(
                    GraphNodeRow(
                        tenant_id=tid,
                        graph_scope=V06_REPORT_SCOPE,
                        node_key=f"v06:{payload['report_id']}",
                        node_type="v06_decision_report",
                        label=payload["report_id"],
                        attributes=payload,
                        created_at=dt,
                    )
                )

            # Seed legacy lifecycle event for rpt-leg-2 -> investigating
            db.add(
                GraphNodeRow(
                    tenant_id=tid,
                    graph_scope=V13_LIFECYCLE_SCOPE,
                    node_key="lc:rpt-leg-2:dec-leg-1",
                    node_type="v13_lifecycle_decision",
                    label="rpt-leg-2 -> investigating",
                    attributes={
                        "decision_id": "dec-leg-1",
                        "seq": 1,
                        "report_id": "rpt-leg-2",
                        "investigation_id": "inv-rpt-leg-2",
                        "from_state": "open",
                        "to_state": "investigating",
                        "owner": "legacy-analyst",
                        "actor": "legacy-analyst",
                        "reason": "Legacy triage",
                        "created_at": (base_dt + timedelta(minutes=4)).isoformat().replace("+00:00", "Z"),
                    },
                    created_at=base_dt + timedelta(minutes=4),
                )
            )

            # Seed 2 new V2.4 reports (including duplicate rpt-shared, plus newest rpt-new-4)
            new_dup = _mk_payload("rpt-shared", base_dt + timedelta(minutes=2), sev="medium")
            new_top = _mk_payload("rpt-new-4", base_dt + timedelta(minutes=5), sev="critical")
            await repo.save_report(db, tenant_id=tid, report=new_dup)
            await repo.save_report(db, tenant_id=tid, report=new_top)
            await repo.append_lifecycle_event(
                db,
                tenant_id=tid,
                record={
                    "decision_id": "dec-new-1",
                    "seq": 1,
                    "report_id": "rpt-new-4",
                    "investigation_id": "inv-rpt-new-4",
                    "from_state": "open",
                    "to_state": "reviewed",
                    "review_outcome": "confirmed",
                    "owner": "v24-analyst",
                    "actor": "v24-analyst",
                    "reason": "V2.4 review",
                    "closure_summary": None,
                    "is_reopen": False,
                    "created_at": (base_dt + timedelta(minutes=6)).isoformat().replace("+00:00", "Z"),
                },
            )
            await db.commit()

            # Expected descending order across merged + deduped union (4 unique reports):
            # 1. rpt-new-4 (+5m), 2. rpt-leg-2 (+3m), 3. rpt-shared (+2m, deduped), 4. rpt-leg-1 (+1m)
            all_4 = await list_v06_reports(db, tenant_id=tid, limit=10, offset=0)
            assert [r["report_id"] for r in all_4] == ["rpt-new-4", "rpt-leg-2", "rpt-shared", "rpt-leg-1"]

            page_1 = await list_v06_reports(db, tenant_id=tid, limit=2, offset=0)
            page_2 = await list_v06_reports(db, tenant_id=tid, limit=2, offset=2)
            assert [r["report_id"] for r in page_1] == ["rpt-new-4", "rpt-leg-2"]
            assert [r["report_id"] for r in page_2] == ["rpt-shared", "rpt-leg-1"]

            # Orchestration overview surfaces both legacy and new lifecycle states
            orch = await get_orchestration_overview(db, tenant_id=tid, limit=10)
            assert orch["total_investigations"] == 4
            assert orch["lifecycle_distribution"] == {
                "open": 2,
                "investigating": 1,
                "reviewed": 1,
                "closed": 0,
            }
            states_by_id = {q["report_id"]: q["lifecycle_state"] for q in orch["prioritized_queue"]}
            assert states_by_id["rpt-leg-2"] == "investigating"
            assert states_by_id["rpt-new-4"] == "reviewed"
            assert states_by_id["rpt-shared"] == "open"
            assert states_by_id["rpt-leg-1"] == "open"
    finally:
        await eng.dispose()


@pytest.mark.asyncio
async def test_orchestration_overview_o1_query_bound(tmp_path: Path) -> None:
    db_file = tmp_path / "v24_o1_orch.sqlite"
    eng = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", future=True)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)
    tid = uuid4()

    sql_counter = {"count": 0}

    @event.listens_for(eng.sync_engine, "before_cursor_execute")
    def _count_sql(_conn, _cursor, _statement, _parameters, _context, _executemany) -> None:
        sql_counter["count"] += 1

    try:
        async with sf() as db:
            # Create 8 reports with lifecycle transitions on half of them
            for idx in range(8):
                rpt = await run_v06_decision_quality(db, tenant_id=tid, events=_sample_events(tid, f"o1-{idx}"))
                if idx % 2 == 0:
                    await record_lifecycle_transition(
                        db,
                        tenant_id=tid,
                        report_id=rpt["report_id"],
                        actor="o1-tester",
                        to_state="investigating",
                        reason=f"Triage {idx}",
                    )

            # Warm any initial schema/table-presence checks, then measure pure O(1) query count
            await get_orchestration_overview(db, tenant_id=tid, limit=20)
            sql_counter["count"] = 0

            orch = await get_orchestration_overview(db, tenant_id=tid, limit=20)
            assert orch["total_investigations"] == 8
            assert sql_counter["count"] <= 6, f"Expected O(1) <= 6 SQL statements, got {sql_counter['count']}"
    finally:
        await eng.dispose()


@pytest.mark.asyncio
async def test_multi_engine_sqlite_lifecycle_safety(tmp_path: Path) -> None:
    # Engine 1: fresh in-memory SQLite
    eng1 = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with eng1.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf1 = async_sessionmaker(eng1, expire_on_commit=False, class_=AsyncSession)
    tid1 = uuid4()

    with ExitStack() as stack:
        spies = _install_live_spies(stack)
        async with sf1() as db1:
            r1 = await run_v06_decision_quality(db1, tenant_id=tid1, events=_sample_events(tid1, "m1"))
            assert r1["agent_count"] == 9
            assert await get_v06_report(db1, tenant_id=tid1, report_id=r1["report_id"]) is not None
        await eng1.dispose()

        # Engine 2: completely fresh temp SQLite file (new sync_engine, must not skip DDL or fail mid-tx)
        db_file2 = tmp_path / "v24_eng2.sqlite"
        eng2 = create_async_engine(f"sqlite+aiosqlite:///{db_file2.as_posix()}", future=True)
        async with eng2.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        sf2 = async_sessionmaker(eng2, expire_on_commit=False, class_=AsyncSession)
        tid2 = uuid4()

        try:
            async with sf2() as db2:
                r2 = await run_v06_decision_quality(db2, tenant_id=tid2, events=_sample_events(tid2, "m2"))
                assert r2["agent_count"] == 9
                fetched = await get_v06_report(db2, tenant_id=tid2, report_id=r2["report_id"])
                assert fetched is not None
                assert fetched["report_id"] == r2["report_id"]
                assert r2["enforcement_enabled"] is False
                assert r2["enforcement_executed"] is False
                assert r2["is_simulated"] is True
                assert r2["can_self_approve"] is False
        finally:
            await eng2.dispose()
        _assert_zero_live_calls(spies)


@pytest.mark.asyncio
async def test_legacy_and_new_pagination_consistent_with_divergent_created_at(tmp_path: Path) -> None:
    """Regression probe: mixed legacy+new dedupe must keep page-by-page pagination consistent without duplicates or drops."""
    db_file = tmp_path / "v24_mixed_divergent_pag.sqlite"
    eng = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", future=True)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)
    tid = uuid4()
    repo = InvestigationRepository()
    base_dt = datetime(2026, 12, 26, 10, 0, 0, tzinfo=timezone.utc)

    def _mk(rid: str, dt: datetime) -> dict:
        return {
            "engine_version": "0.6.0",
            "report_id": rid,
            "investigation_id": f"inv-{rid}",
            "created_at": dt.isoformat().replace("+00:00", "Z"),
            "agent_count": 9,
            "consensus": {"outcome": "accepted", "weighted_confidence": 0.8},
            "risk_intelligence": {"severity": "medium", "risk_score": 50, "confidence": 0.8},
            "agent_disagreements": [],
            "is_simulated": True,
            "enforcement_enabled": False,
            "enforcement_executed": False,
            "can_self_approve": False,
        }

    try:
        async with sf() as db:
            await repo.ensure_tables(db)
            for rid, dt in [
                ("rpt-dup", base_dt + timedelta(minutes=100)),
                ("rpt-leg", base_dt + timedelta(minutes=50)),
            ]:
                db.add(
                    GraphNodeRow(
                        tenant_id=tid,
                        graph_scope=V06_REPORT_SCOPE,
                        node_key=f"v06:{rid}",
                        node_type="v06_decision_report",
                        label=rid,
                        attributes=_mk(rid, dt),
                        created_at=dt,
                    )
                )
            await repo.save_report(db, tenant_id=tid, report=_mk("rpt-new", base_dt + timedelta(minutes=80)))
            await repo.save_report(db, tenant_id=tid, report=_mk("rpt-dup", base_dt + timedelta(minutes=10)))
            await db.commit()

            all_ids = [r["report_id"] for r in await list_v06_reports(db, tenant_id=tid, limit=10, offset=0)]
            assert len(all_ids) == 3

            paged_ids = []
            for offset in range(len(all_ids)):
                page = await list_v06_reports(db, tenant_id=tid, limit=1, offset=offset)
                assert len(page) == 1
                paged_ids.append(page[0]["report_id"])

            assert paged_ids == all_ids
    finally:
        await eng.dispose()
