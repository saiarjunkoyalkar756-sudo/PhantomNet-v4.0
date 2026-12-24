"""Phase 3 transparency tests: honest planner source metadata (llm vs deterministic_fallback)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend_api.runtime.planner import AutonomousPlanner
from backend_api.shared.database import Base, ExecutionEventRow, TaskSessionRow, Tenant


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


class _UnconfiguredLlm:
    provider = ""
    model = ""
    configured = False


class _MockConfiguredLlm:
    provider = "openai"
    model = "gpt-4o-mini"
    configured = True

    def complete_json(self, *, system_prompt: str, user_prompt: str):
        return {
            "complete": False,
            "summary": "LLM generated plan.",
            "intents": [
                {
                    "idempotency_key": "llm-step-1",
                    "intent_type": "summarize",
                    "title": "Summarize via LLM plan",
                    "objective": "Summarize synthetic text.",
                    "priority": 10,
                    "depends_on": [],
                    "input_payload": {},
                }
            ],
        }


@pytest.mark.asyncio
async def test_planner_records_deterministic_fallback_vs_llm_source(tmp_path):
    db_path = tmp_path / "phase3_transparency.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
    event.listen(engine.sync_engine, "connect", _enable_sqlite_fk)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    tid = uuid4()
    async with factory() as session:
        session.add(Tenant(id=tid, name=f"t-{tid.hex[:6]}"))
        await session.flush()
        t_fallback = TaskSessionRow(tenant_id=tid, title="Fallback Task", status="queued", priority="medium", agent_key="planner", summary="Test", checkpoint={})
        t_llm = TaskSessionRow(tenant_id=tid, title="LLM Task", status="queued", priority="medium", agent_key="planner", summary="Test", checkpoint={})
        session.add_all([t_fallback, t_llm])
        await session.flush()

        await AutonomousPlanner(llm_client=_UnconfiguredLlm()).plan_next(session, tenant_id=tid, task=t_fallback)
        await AutonomousPlanner(llm_client=_MockConfiguredLlm()).plan_next(session, tenant_id=tid, task=t_llm)
        await session.commit()

    async with factory() as session:
        ev_fb = (
            await session.execute(
                select(ExecutionEventRow).where(
                    ExecutionEventRow.task_id == t_fallback.id,
                    ExecutionEventRow.action == "planner.plan_created",
                )
            )
        ).scalar_one()
        assert ev_fb.payload["plan_source"] == "deterministic_fallback"
        assert "provider" not in ev_fb.payload

        ev_llm = (
            await session.execute(
                select(ExecutionEventRow).where(
                    ExecutionEventRow.task_id == t_llm.id,
                    ExecutionEventRow.action == "planner.plan_created",
                )
            )
        ).scalar_one()
        assert ev_llm.payload["plan_source"] == "llm"
        assert ev_llm.payload["provider"] == "openai"
        assert ev_llm.payload["model"] == "gpt-4o-mini"

    await engine.dispose()
