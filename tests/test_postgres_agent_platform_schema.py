"""Tests for PostgreSQL-first generic agent platform schema, isolation, migration, and graph store parity."""

from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.attack_graph_engine.governed_attack_paths import (
    AttackGraphEdge,
    AttackGraphNode,
    AttackPathQuery,
    InMemoryTenantGraphStore,
)
from backend_api.attack_graph_engine.postgres_graph_store import PostgresTenantGraphStore
from backend_api.shared.database import (
    AgentSessionRow,
    AgentStateRow,
    Base,
    ExecutionEventRow,
    GraphEdgeRow,
    GraphNodeRow,
    MemoryRecordRow,
    TaskSessionRow,
    TaskStepRow,
    Tenant,
)
from backend_api.shared.execution_event_repository import ExecutionEventRepository


REPO_ROOT = Path(__file__).resolve().parent.parent


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@pytest.fixture()
async def async_sqlite_session_factory(tmp_path):
    db_path = tmp_path / "agent_platform_test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
    event.listen(engine.sync_engine, "connect", _enable_sqlite_fk)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    yield factory
    await engine.dispose()


async def _seed_tenants(factory):
    t1 = uuid4()
    t2 = uuid4()
    async with factory() as session:
        session.add(Tenant(id=t1, name=f"tenant-{t1.hex[:8]}"))
        session.add(Tenant(id=t2, name=f"tenant-{t2.hex[:8]}"))
        await session.commit()
    return t1, t2


@pytest.mark.asyncio
async def test_generic_agent_models_crud_and_cascade(async_sqlite_session_factory):
    t1, _t2 = await _seed_tenants(async_sqlite_session_factory)

    async with async_sqlite_session_factory() as session:
        agent_session = AgentSessionRow(
            tenant_id=t1,
            title="Migration planning",
            agent_key="planner",
            status="active",
            metadata_json={"origin": "workspace"},
        )
        session.add(agent_session)
        await session.flush()

        task = TaskSessionRow(
            tenant_id=t1,
            agent_session_id=agent_session.id,
            title="Draft schema",
            priority="high",
            status="running",
            progress=40,
            agent_key="planner",
            checkpoint={"step": 1},
        )
        session.add(task)
        await session.flush()

        step = TaskStepRow(
            tenant_id=t1,
            task_id=task.id,
            step_order=1,
            title="Inspect existing tables",
            status="completed",
            duration_ms=420,
            output={"count": 8},
        )
        state = AgentStateRow(
            tenant_id=t1,
            agent_session_id=agent_session.id,
            state_key="cursor",
            state_value={"offset": 12},
            version=1,
        )
        memory = MemoryRecordRow(
            tenant_id=t1,
            source_session_id=agent_session.id,
            memory_type="semantic",
            title="SQLite compatibility",
            content="Reuse custom UUID TypeDecorator.",
            tags=["db", "sqlite"],
            confidence=0.99,
        )
        session.add_all([step, state, memory])
        await session.commit()

        # Verify persisted
        assert (await session.execute(select(TaskStepRow).where(TaskStepRow.task_id == task.id))).scalar_one().title == "Inspect existing tables"
        assert (await session.execute(select(AgentStateRow).where(AgentStateRow.agent_session_id == agent_session.id))).scalar_one().state_key == "cursor"
        assert (await session.execute(select(MemoryRecordRow).where(MemoryRecordRow.tenant_id == t1))).scalar_one().memory_type == "semantic"

        # Cascade delete task -> task_steps
        await session.delete(task)
        await session.commit()
        assert (await session.execute(select(TaskStepRow).where(TaskStepRow.task_id == task.id))).scalars().all() == []

        # Cascade delete agent_session -> agent_states
        await session.delete(agent_session)
        await session.commit()
        assert (await session.execute(select(AgentStateRow).where(AgentStateRow.agent_session_id == agent_session.id))).scalars().all() == []


@pytest.mark.asyncio
async def test_graph_edge_rejects_cross_tenant_and_cross_scope_at_db_level(async_sqlite_session_factory):
    t1, t2 = await _seed_tenants(async_sqlite_session_factory)

    async with async_sqlite_session_factory() as session:
        n1_t1 = GraphNodeRow(tenant_id=t1, graph_scope="knowledge", node_key="a", node_type="entity", label="A")
        n2_t2 = GraphNodeRow(tenant_id=t2, graph_scope="knowledge", node_key="b", node_type="entity", label="B")
        n3_t1_wf = GraphNodeRow(tenant_id=t1, graph_scope="workflow", node_key="c", node_type="task", label="C")
        session.add_all([n1_t1, n2_t2, n3_t1_wf])
        await session.commit()

    # Cross-tenant edge MUST fail at the DB composite FK constraint
    async with async_sqlite_session_factory() as session:
        session.add(
            GraphEdgeRow(
                tenant_id=t1,
                graph_scope="knowledge",
                source_node_id=n1_t1.id,
                target_node_id=n2_t2.id,
                relation="illegal_cross_tenant",
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()

    # Cross-scope edge within the SAME tenant MUST also fail at the DB composite FK constraint
    async with async_sqlite_session_factory() as session:
        session.add(
            GraphEdgeRow(
                tenant_id=t1,
                graph_scope="knowledge",
                source_node_id=n1_t1.id,
                target_node_id=n3_t1_wf.id,
                relation="illegal_cross_scope",
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


@pytest.mark.asyncio
async def test_execution_events_are_append_only(async_sqlite_session_factory):
    t1, t2 = await _seed_tenants(async_sqlite_session_factory)
    repo = ExecutionEventRepository()

    # Repository surface exposes no update or delete methods
    assert not hasattr(repo, "update_event")
    assert not hasattr(repo, "delete_event")

    async with async_sqlite_session_factory() as session:
        ev = await repo.append_event(
            session,
            tenant_id=t1,
            actor="planner",
            action="task.created",
            message="Created task",
            payload={"k": "v"},
        )
        await session.commit()

        # Tenant isolation
        assert len(await repo.list_events(session, tenant_id=t1)) == 1
        assert await repo.list_events(session, tenant_id=t2) == []

        # Attempted ORM update MUST raise
        ev.message = "tampered"
        with pytest.raises(RuntimeError, match="append-only"):
            await session.flush()
        await session.rollback()

    async with async_sqlite_session_factory() as session:
        ev_reloaded = (await session.execute(select(ExecutionEventRow).where(ExecutionEventRow.tenant_id == t1))).scalar_one()
        assert ev_reloaded.message == "Created task"
        await session.delete(ev_reloaded)
        with pytest.raises(RuntimeError, match="append-only"):
            await session.flush()
        await session.rollback()


@pytest.mark.asyncio
async def test_postgres_graph_store_parity_with_in_memory(async_sqlite_session_factory):
    t1, t2 = await _seed_tenants(async_sqlite_session_factory)
    t1_str, t2_str = str(t1), str(t2)

    nodes = [
        AttackGraphNode(node_id="asset:web-1", tenant_id=t1_str, kind="asset", label="web-1", risk_score=20, evidence_ids=["ev-1"]),
        AttackGraphNode(node_id="det:1", tenant_id=t1_str, kind="detection", label="det-1", risk_score=70, evidence_ids=["ev-2"]),
        AttackGraphNode(node_id="alert:1", tenant_id=t1_str, kind="alert", label="alert-1", risk_score=80, evidence_ids=["ev-3"]),
        AttackGraphNode(node_id="case:1", tenant_id=t1_str, kind="case", label="case-1", risk_score=45, evidence_ids=["ev-4"]),
    ]
    edges = [
        AttackGraphEdge(source_node_id="asset:web-1", target_node_id="det:1", relationship="DETECTION_OBSERVED_ON_ASSET", evidence_ids=["ev-2"], risk_score=10),
        AttackGraphEdge(source_node_id="det:1", target_node_id="alert:1", relationship="ALERT_DERIVED_FROM_DETECTION", evidence_ids=["ev-3"], risk_score=15),
        AttackGraphEdge(source_node_id="alert:1", target_node_id="case:1", relationship="CASE_INVESTIGATES_ALERT", evidence_ids=["ev-4"], risk_score=5),
    ]
    query = AttackPathQuery(source_node_id="asset:web-1", target_node_id="case:1", max_hops=4, max_paths=5)

    mem_store = InMemoryTenantGraphStore()
    pg_store = PostgresTenantGraphStore(session_factory=async_sqlite_session_factory)

    mem_proj = await mem_store.replace_snapshot(t1_str, nodes, edges)
    pg_proj = await pg_store.replace_snapshot(t1_str, nodes, edges)
    assert pg_proj.node_count == mem_proj.node_count == 4
    assert pg_proj.edge_count == mem_proj.edge_count == 3

    mem_analysis = await mem_store.analyze(t1_str, query)
    pg_analysis = await pg_store.analyze(t1_str, query)
    assert pg_analysis.tenant_id == mem_analysis.tenant_id
    assert pg_analysis.paths == mem_analysis.paths
    assert pg_analysis.nodes == mem_analysis.nodes
    assert pg_analysis.analysis_mode == "read_only"

    # Tenant 2 cannot see Tenant 1's graph nodes
    with pytest.raises(LookupError):
        await pg_store.analyze(t2_str, query)

    # Cross-tenant node in snapshot is rejected
    foreign_node = AttackGraphNode(node_id="asset:foreign", tenant_id=t2_str, kind="asset", label="foreign", risk_score=10)
    with pytest.raises(ValueError, match="different tenant"):
        await pg_store.replace_snapshot(t1_str, [*nodes, foreign_node], [])


def test_alembic_migration_upgrade_downgrade_on_temp_sqlite(tmp_path):
    """Run the new migration upgrade/downgrade directly against an isolated temp SQLite DB."""
    db_path = tmp_path / "alembic_migration_check.db"
    alembic_cfg = Config(str(REPO_ROOT / "backend_api" / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(REPO_ROOT / "backend_api" / "alembic"))
    # Use sync sqlite for direct Alembic check via env var override only on the temp DB
    sync_url = f"sqlite:///{db_path}"
    sync_engine = create_engine(sync_url)

    # Verify revision chain metadata without touching any user DB
    from alembic.script import ScriptDirectory
    script = ScriptDirectory.from_config(alembic_cfg)
    head = script.get_current_head()
    assert head == "a1b2c3d4e5f7"
    rev = script.get_revision("a1b2c3d4e5f7")
    assert rev.down_revision == "d9e0f1a2b3c4"

    # Execute upgrade() and downgrade() directly in an isolated MigrationContext
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    import importlib.util

    mig_path = REPO_ROOT / "backend_api" / "alembic" / "versions" / "a1b2c3d4e5f7_add_generic_agent_platform_tables.py"
    spec = importlib.util.spec_from_file_location("mig_generic_agent", mig_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    expected_tables = {
        "agent_sessions",
        "task_sessions",
        "task_steps",
        "agent_states",
        "graph_nodes",
        "graph_edges",
        "execution_events",
        "memory_records",
    }

    with sync_engine.begin() as conn:
        # Minimal parent tables required for FK references in isolated test
        Tenant.__table__.create(conn)
        from backend_api.shared.database import User
        User.__table__.create(conn)

        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            mod.upgrade()

        after_upgrade = set(inspect(conn).get_table_names())
        assert expected_tables.issubset(after_upgrade)

        with Operations.context(ctx):
            mod.downgrade()

        after_downgrade = set(inspect(conn).get_table_names())
        assert expected_tables.isdisjoint(after_downgrade)

    sync_engine.dispose()
    assert not os.environ.get("PHANTOMNET_MIGRATED_PROD")
