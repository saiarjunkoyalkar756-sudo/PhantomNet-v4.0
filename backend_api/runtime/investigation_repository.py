# SPDX-License-Identifier: MIT
"""Dedicated relational persistence repository for V0.6–V1.5 investigations.

Replaces single-table `GraphNodeRow` JSON overloading with 4 normalized,
tenant-scoped tables under an isolated `INVESTIGATION_METADATA`:
  - `investigation_reports`
  - `investigation_analyst_notes`
  - `investigation_lifecycle_events` (strictly append-only)
  - `investigation_copilot_decisions`

Provides seamless read-only fallback/merge for legacy `GraphNodeRow` rows under
`v06_decision_report`, `v12_analyst_note`, `v13_lifecycle_decision`, and
`v14_copilot_decision`, without modifying protected `backend_api/shared/database.py`
or Alembic migration files.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any
from uuid import UUID
import weakref

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    event,
    inspect,
    or_,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import declarative_base

from backend_api.shared.database import GraphNodeRow

V06_REPORT_SCOPE = "v06_decision_report"
V12_ANALYST_NOTE_SCOPE = "v12_analyst_note"
V13_LIFECYCLE_SCOPE = "v13_lifecycle_decision"
V14_COPILOT_DECISION_SCOPE = "v14_copilot_decision"

INVESTIGATION_METADATA = MetaData()
InvestigationBase = declarative_base(metadata=INVESTIGATION_METADATA)


class InvestigationReportRow(InvestigationBase):
    """Normalized relational row for persisted V0.6+ decision-quality reports."""

    __tablename__ = "investigation_reports"
    __table_args__ = (
        UniqueConstraint("tenant_id", "report_id", name="uq_inv_reports_tenant_report"),
        Index("ix_inv_reports_tenant_created", "tenant_id", "created_at"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(String(36), nullable=False, index=True)
    report_id = Column(String(64), nullable=False, index=True)
    investigation_id = Column(String(64), nullable=False, index=True)
    v05_report_id = Column(String(64), nullable=True)
    content_fingerprint = Column(String(64), nullable=True, index=True)
    consensus_outcome = Column(String(32), nullable=True, index=True)
    severity = Column(String(16), nullable=True, index=True)
    risk_score = Column(Integer, nullable=False, default=0)
    weighted_confidence = Column(Float, nullable=False, default=0.0)
    challenge_status = Column(String(32), nullable=True)
    evidence_quality = Column(String(16), nullable=True)
    completeness_score = Column(Float, nullable=False, default=0.0)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)
    payload_json = Column(JSON, nullable=False, default=dict)


class InvestigationAnalystNoteRow(InvestigationBase):
    """Normalized relational row for V1.2 analyst review notes."""

    __tablename__ = "investigation_analyst_notes"
    __table_args__ = (
        UniqueConstraint("tenant_id", "note_id", name="uq_inv_notes_tenant_note"),
        Index("ix_inv_notes_tenant_report_created", "tenant_id", "report_id", "created_at"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(String(36), nullable=False, index=True)
    note_id = Column(String(64), nullable=False)
    report_id = Column(String(64), nullable=False, index=True)
    investigation_id = Column(String(64), nullable=True)
    actor = Column(String(128), nullable=False)
    review_status = Column(String(32), nullable=False, index=True)
    note = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)
    payload_json = Column(JSON, nullable=False, default=dict)


class InvestigationLifecycleEventRow(InvestigationBase):
    """Strictly append-only relational row for V1.3 investigation lifecycle events."""

    __tablename__ = "investigation_lifecycle_events"
    __table_args__ = (
        UniqueConstraint("tenant_id", "decision_id", name="uq_inv_lifecycle_tenant_decision"),
        UniqueConstraint("tenant_id", "report_id", "seq", name="uq_inv_lifecycle_tenant_report_seq"),
        Index("ix_inv_lifecycle_tenant_report_seq", "tenant_id", "report_id", "seq"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(String(36), nullable=False, index=True)
    decision_id = Column(String(64), nullable=False)
    report_id = Column(String(64), nullable=False, index=True)
    investigation_id = Column(String(64), nullable=True)
    seq = Column(Integer, nullable=False)
    from_state = Column(String(32), nullable=False)
    to_state = Column(String(32), nullable=False, index=True)
    review_outcome = Column(String(32), nullable=True)
    owner = Column(String(128), nullable=True)
    actor = Column(String(128), nullable=False)
    reason = Column(Text, nullable=False)
    closure_summary = Column(Text, nullable=True)
    is_reopen = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)
    payload_json = Column(JSON, nullable=False, default=dict)


@event.listens_for(InvestigationLifecycleEventRow, "before_update")
def _reject_lifecycle_event_update(_mapper: Any, _connection: Any, _target: Any) -> None:
    raise RuntimeError("investigation_lifecycle_events are strictly append-only and cannot be updated.")


@event.listens_for(InvestigationLifecycleEventRow, "before_delete")
def _reject_lifecycle_event_delete(_mapper: Any, _connection: Any, _target: Any) -> None:
    raise RuntimeError("investigation_lifecycle_events are strictly append-only and cannot be deleted.")


class InvestigationCopilotDecisionRow(InvestigationBase):
    """Normalized relational row for V1.4 analyst copilot recommendation decisions."""

    __tablename__ = "investigation_copilot_decisions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "decision_id", name="uq_inv_copilot_tenant_decision"),
        Index("ix_inv_copilot_tenant_report_created", "tenant_id", "report_id", "created_at"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(String(36), nullable=False, index=True)
    decision_id = Column(String(64), nullable=False)
    report_id = Column(String(64), nullable=False, index=True)
    step_id = Column(String(64), nullable=False)
    decision = Column(String(32), nullable=False)
    rationale = Column(Text, nullable=False, default="")
    actor = Column(String(128), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)
    payload_json = Column(JSON, nullable=False, default=dict)


_INITIALIZED_ENGINES: weakref.WeakKeyDictionary[Any, bool] = weakref.WeakKeyDictionary()
_HAS_GRAPH_NODES_CACHE: weakref.WeakKeyDictionary[Any, bool] = weakref.WeakKeyDictionary()
_LOOP_LOCKS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = weakref.WeakKeyDictionary()


def _get_loop_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lock = _LOOP_LOCKS.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _LOOP_LOCKS[loop] = lock
    return lock


def _normalize_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    raw = str(value or "").strip()
    if raw:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(raw)
            if parsed.tzinfo is None:
                return parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
        except ValueError:
            pass
    return datetime.fromtimestamp(0, tz=timezone.utc)


def _parse_created_at(value: Any) -> datetime:
    if isinstance(value, datetime):
        return _normalize_dt(value)
    raw = str(value or "").strip()
    if raw:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(raw)
            if parsed.tzinfo is None:
                return parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc)


def _tenant_str(tenant_id: UUID | str) -> str:
    return str(UUID(str(tenant_id)))


def _tenant_uuid(tenant_id: UUID | str) -> UUID:
    return tenant_id if isinstance(tenant_id, UUID) else UUID(str(tenant_id))


async def _legacy_graph_nodes_present(db: AsyncSession) -> bool:
    conn = await db.connection()
    sync_engine = conn.sync_engine
    if _HAS_GRAPH_NODES_CACHE.get(sync_engine):
        return True
    has_tbl = await conn.run_sync(lambda c: inspect(c).has_table("graph_nodes"))
    if has_tbl:
        _HAS_GRAPH_NODES_CACHE[sync_engine] = True
    return bool(has_tbl)


class InvestigationRepository:
    """Tenant-isolated relational repository with read-only legacy GraphNodeRow fallback."""

    async def ensure_tables(self, db: AsyncSession) -> None:
        was_in_tx = db.in_transaction()
        conn = await db.connection()
        sync_engine = conn.sync_engine
        if _INITIALIZED_ENGINES.get(sync_engine):
            return
        async with _get_loop_lock():
            if _INITIALIZED_ENGINES.get(sync_engine):
                return
            await conn.run_sync(INVESTIGATION_METADATA.create_all, checkfirst=True)
            if not was_in_tx:
                await db.commit()
                _INITIALIZED_ENGINES[sync_engine] = True

    async def save_report(
        self,
        db: AsyncSession,
        *,
        tenant_id: UUID | str,
        report: dict[str, Any],
    ) -> None:
        await self.ensure_tables(db)
        tid = _tenant_str(tenant_id)
        consensus = dict(report.get("consensus") or {})
        risk = dict(report.get("risk_intelligence") or {})
        challenge = dict(report.get("independent_challenge") or {})
        ev_intel = dict(report.get("evidence_intelligence") or {})
        completeness = dict(report.get("evidence_completeness") or {})
        row = InvestigationReportRow(
            tenant_id=tid,
            report_id=str(report["report_id"]),
            investigation_id=str(report.get("investigation_id") or ""),
            v05_report_id=str(report.get("v05_report_id") or "") or None,
            content_fingerprint=str(report.get("content_fingerprint") or "") or None,
            consensus_outcome=str(consensus.get("outcome") or "") or None,
            severity=str(risk.get("severity") or "") or None,
            risk_score=int(risk.get("risk_score") or 0),
            weighted_confidence=float(consensus.get("weighted_confidence") or 0.0),
            challenge_status=str(challenge.get("challenge_status") or "") or None,
            evidence_quality=str(ev_intel.get("quality") or "") or None,
            completeness_score=float(completeness.get("score") or 0.0),
            created_at=_parse_created_at(report.get("created_at")),
            payload_json=dict(report),
        )
        db.add(row)

    async def get_report(
        self,
        db: AsyncSession,
        *,
        tenant_id: UUID | str,
        report_id: str,
    ) -> dict[str, Any] | None:
        await self.ensure_tables(db)
        tid_str = _tenant_str(tenant_id)
        stmt = select(InvestigationReportRow).where(
            InvestigationReportRow.tenant_id == tid_str,
            InvestigationReportRow.report_id == report_id,
        )
        row = (await db.execute(stmt)).scalar_one_or_none()
        if row is not None:
            return dict(row.payload_json or {})

        if not await _legacy_graph_nodes_present(db):
            return None

        legacy_stmt = select(GraphNodeRow).where(
            GraphNodeRow.tenant_id == _tenant_uuid(tenant_id),
            GraphNodeRow.graph_scope == V06_REPORT_SCOPE,
            GraphNodeRow.node_key == f"v06:{report_id}",
        )
        legacy_row = (await db.execute(legacy_stmt)).scalar_one_or_none()
        return dict(legacy_row.attributes or {}) if legacy_row is not None else None

    async def list_reports(
        self,
        db: AsyncSession,
        *,
        tenant_id: UUID | str,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        await self.ensure_tables(db)
        safe_limit = max(1, min(limit, 100))
        safe_offset = max(0, offset)
        tid_str = _tenant_str(tenant_id)

        legacy_rows: list[GraphNodeRow] = []
        if await _legacy_graph_nodes_present(db):
            legacy_stmt = (
                select(GraphNodeRow)
                .where(
                    GraphNodeRow.tenant_id == _tenant_uuid(tenant_id),
                    GraphNodeRow.graph_scope == V06_REPORT_SCOPE,
                    GraphNodeRow.node_type == "v06_decision_report",
                )
                .order_by(GraphNodeRow.created_at.desc(), GraphNodeRow.node_key.desc())
            )
            legacy_rows = list((await db.execute(legacy_stmt)).scalars().all())

        if not legacy_rows:
            stmt = (
                select(InvestigationReportRow)
                .where(InvestigationReportRow.tenant_id == tid_str)
                .order_by(
                    InvestigationReportRow.created_at.desc(),
                    InvestigationReportRow.id.desc(),
                )
                .offset(safe_offset)
                .limit(safe_limit)
            )
            rows = (await db.execute(stmt)).scalars().all()
            return [dict(r.payload_json or {}) for r in rows]

        # Legacy rows exist: fetch full tenant set from both stores so authoritative
        # relational rows always override legacy GraphNodeRow entries even when
        # timestamps diverge across pagination boundaries, then sort and slice.
        new_stmt = (
            select(InvestigationReportRow)
            .where(InvestigationReportRow.tenant_id == tid_str)
            .order_by(
                InvestigationReportRow.created_at.desc(),
                InvestigationReportRow.report_id.desc(),
            )
        )
        new_rows = (await db.execute(new_stmt)).scalars().all()

        merged: dict[str, tuple[datetime, str, dict[str, Any]]] = {}
        for lr in legacy_rows:
            payload = dict(lr.attributes or {})
            rid = str(payload.get("report_id") or "")
            if not rid:
                continue
            dt = _normalize_dt(payload.get("created_at") or lr.created_at)
            merged[rid] = (dt, rid, payload)

        for nr in new_rows:
            payload = dict(nr.payload_json or {})
            rid = str(nr.report_id or payload.get("report_id") or "")
            if not rid:
                continue
            dt = _normalize_dt(nr.created_at or payload.get("created_at"))
            merged[rid] = (dt, rid, payload)

        ordered = sorted(merged.values(), key=lambda item: (item[0], item[1]), reverse=True)
        return [item[2] for item in ordered[safe_offset : safe_offset + safe_limit]]

    async def save_analyst_note(
        self,
        db: AsyncSession,
        *,
        tenant_id: UUID | str,
        note_payload: dict[str, Any],
    ) -> None:
        await self.ensure_tables(db)
        tid = _tenant_str(tenant_id)
        row = InvestigationAnalystNoteRow(
            tenant_id=tid,
            note_id=str(note_payload["note_id"]),
            report_id=str(note_payload["report_id"]),
            investigation_id=str(note_payload.get("investigation_id") or "") or None,
            actor=str(note_payload["actor"]),
            review_status=str(note_payload["review_status"]),
            note=str(note_payload["note"]),
            created_at=_parse_created_at(note_payload.get("created_at")),
            payload_json=dict(note_payload),
        )
        db.add(row)

    async def list_analyst_notes(
        self,
        db: AsyncSession,
        *,
        tenant_id: UUID | str,
        report_id: str,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        await self.ensure_tables(db)
        safe_limit = max(1, min(limit, 100))
        tid_str = _tenant_str(tenant_id)

        stmt = (
            select(InvestigationAnalystNoteRow)
            .where(
                InvestigationAnalystNoteRow.tenant_id == tid_str,
                InvestigationAnalystNoteRow.report_id == report_id,
            )
            .order_by(
                InvestigationAnalystNoteRow.created_at.desc(),
                InvestigationAnalystNoteRow.id.desc(),
            )
            .limit(safe_limit)
        )
        new_rows = (await db.execute(stmt)).scalars().all()

        legacy_rows: list[GraphNodeRow] = []
        if await _legacy_graph_nodes_present(db):
            legacy_stmt = (
                select(GraphNodeRow)
                .where(
                    GraphNodeRow.tenant_id == _tenant_uuid(tenant_id),
                    GraphNodeRow.graph_scope == V12_ANALYST_NOTE_SCOPE,
                    GraphNodeRow.node_type == "v12_analyst_note",
                    GraphNodeRow.node_key.like(f"note:{report_id}:%"),
                )
                .order_by(GraphNodeRow.created_at.desc())
                .limit(safe_limit)
            )
            legacy_rows = list((await db.execute(legacy_stmt)).scalars().all())

        if not legacy_rows:
            return [dict(r.payload_json or {}) for r in new_rows]

        merged: dict[str, tuple[datetime, str, dict[str, Any]]] = {}
        for lr in legacy_rows:
            payload = dict(lr.attributes or {})
            nid = str(payload.get("note_id") or "")
            if nid:
                merged[nid] = (_normalize_dt(payload.get("created_at") or lr.created_at), nid, payload)
        for nr in new_rows:
            payload = dict(nr.payload_json or {})
            nid = str(nr.note_id or payload.get("note_id") or "")
            if nid:
                merged[nid] = (_normalize_dt(nr.created_at or payload.get("created_at")), nid, payload)

        ordered = sorted(merged.values(), key=lambda item: (item[0], item[1]), reverse=True)
        return [item[2] for item in ordered[:safe_limit]]

    async def append_lifecycle_event(
        self,
        db: AsyncSession,
        *,
        tenant_id: UUID | str,
        record: dict[str, Any],
    ) -> None:
        """Strictly append-only lifecycle transition persistence."""
        await self.ensure_tables(db)
        tid = _tenant_str(tenant_id)
        row = InvestigationLifecycleEventRow(
            tenant_id=tid,
            decision_id=str(record["decision_id"]),
            report_id=str(record["report_id"]),
            investigation_id=str(record.get("investigation_id") or "") or None,
            seq=int(record["seq"]),
            from_state=str(record["from_state"]),
            to_state=str(record["to_state"]),
            review_outcome=str(record["review_outcome"]) if record.get("review_outcome") else None,
            owner=str(record["owner"]) if record.get("owner") else None,
            actor=str(record["actor"]),
            reason=str(record["reason"]),
            closure_summary=str(record["closure_summary"]) if record.get("closure_summary") else None,
            is_reopen=bool(record.get("is_reopen", False)),
            created_at=_parse_created_at(record.get("created_at")),
            payload_json=dict(record),
        )
        db.add(row)

    async def list_lifecycle_events(
        self,
        db: AsyncSession,
        *,
        tenant_id: UUID | str,
        report_id: str,
    ) -> list[dict[str, Any]]:
        grouped = await self.batch_list_lifecycle_events(
            db,
            tenant_id=tenant_id,
            report_ids=[report_id],
        )
        return grouped.get(report_id, [])

    async def batch_list_lifecycle_events(
        self,
        db: AsyncSession,
        *,
        tenant_id: UUID | str,
        report_ids: list[str],
    ) -> dict[str, list[dict[str, Any]]]:
        """Fetch lifecycle histories for all `report_ids` in O(1) (<= 2) queries."""
        await self.ensure_tables(db)
        clean_ids = [str(rid) for rid in report_ids if str(rid)]
        if not clean_ids:
            return {}

        tid_str = _tenant_str(tenant_id)
        new_stmt = (
            select(InvestigationLifecycleEventRow)
            .where(
                InvestigationLifecycleEventRow.tenant_id == tid_str,
                InvestigationLifecycleEventRow.report_id.in_(clean_ids),
            )
            .order_by(
                InvestigationLifecycleEventRow.report_id.asc(),
                InvestigationLifecycleEventRow.seq.asc(),
            )
        )
        new_rows = (await db.execute(new_stmt)).scalars().all()

        legacy_rows: list[GraphNodeRow] = []
        if await _legacy_graph_nodes_present(db):
            key_filters = [GraphNodeRow.node_key.like(f"lc:{rid}:%") for rid in clean_ids]
            legacy_stmt = (
                select(GraphNodeRow)
                .where(
                    GraphNodeRow.tenant_id == _tenant_uuid(tenant_id),
                    GraphNodeRow.graph_scope == V13_LIFECYCLE_SCOPE,
                    GraphNodeRow.node_type == "v13_lifecycle_decision",
                    or_(*key_filters),
                )
                .order_by(GraphNodeRow.created_at.asc())
            )
            legacy_rows = list((await db.execute(legacy_stmt)).scalars().all())

        by_report: dict[str, dict[str, dict[str, Any]]] = {rid: {} for rid in clean_ids}
        for lr in legacy_rows:
            payload = dict(lr.attributes or {})
            rid = str(payload.get("report_id") or "")
            did = str(payload.get("decision_id") or "")
            if rid in by_report and did:
                by_report[rid][did] = payload

        for nr in new_rows:
            payload = dict(nr.payload_json or {})
            rid = str(nr.report_id or payload.get("report_id") or "")
            did = str(nr.decision_id or payload.get("decision_id") or "")
            if rid in by_report and did:
                by_report[rid][did] = payload

        return {
            rid: sorted(items.values(), key=lambda h: (int(h.get("seq", 0)), str(h.get("decision_id") or "")))
            for rid, items in by_report.items()
        }

    async def save_copilot_decision(
        self,
        db: AsyncSession,
        *,
        tenant_id: UUID | str,
        decision_payload: dict[str, Any],
    ) -> None:
        await self.ensure_tables(db)
        tid = _tenant_str(tenant_id)
        row = InvestigationCopilotDecisionRow(
            tenant_id=tid,
            decision_id=str(decision_payload["decision_id"]),
            report_id=str(decision_payload["report_id"]),
            step_id=str(decision_payload["step_id"]),
            decision=str(decision_payload["decision"]),
            rationale=str(decision_payload.get("rationale") or ""),
            actor=str(decision_payload["actor"]),
            created_at=_parse_created_at(decision_payload.get("created_at")),
            payload_json=dict(decision_payload),
        )
        db.add(row)

    async def list_copilot_decisions(
        self,
        db: AsyncSession,
        *,
        tenant_id: UUID | str,
        report_id: str,
    ) -> list[dict[str, Any]]:
        await self.ensure_tables(db)
        tid_str = _tenant_str(tenant_id)

        stmt = (
            select(InvestigationCopilotDecisionRow)
            .where(
                InvestigationCopilotDecisionRow.tenant_id == tid_str,
                InvestigationCopilotDecisionRow.report_id == report_id,
            )
            .order_by(
                InvestigationCopilotDecisionRow.created_at.desc(),
                InvestigationCopilotDecisionRow.id.desc(),
            )
        )
        new_rows = (await db.execute(stmt)).scalars().all()

        legacy_rows: list[GraphNodeRow] = []
        if await _legacy_graph_nodes_present(db):
            legacy_stmt = (
                select(GraphNodeRow)
                .where(
                    GraphNodeRow.tenant_id == _tenant_uuid(tenant_id),
                    GraphNodeRow.graph_scope == V14_COPILOT_DECISION_SCOPE,
                    GraphNodeRow.node_type == "v14_copilot_decision",
                    GraphNodeRow.node_key.like(f"cop:{report_id}:%"),
                )
                .order_by(GraphNodeRow.created_at.desc())
            )
            legacy_rows = list((await db.execute(legacy_stmt)).scalars().all())

        if not legacy_rows:
            return [dict(r.payload_json or {}) for r in new_rows]

        merged: dict[str, tuple[datetime, str, dict[str, Any]]] = {}
        for lr in legacy_rows:
            payload = dict(lr.attributes or {})
            did = str(payload.get("decision_id") or "")
            if did:
                merged[did] = (_normalize_dt(payload.get("created_at") or lr.created_at), did, payload)
        for nr in new_rows:
            payload = dict(nr.payload_json or {})
            did = str(nr.decision_id or payload.get("decision_id") or "")
            if did:
                merged[did] = (_normalize_dt(nr.created_at or payload.get("created_at")), did, payload)

        ordered = sorted(merged.values(), key=lambda item: (item[0], item[1]), reverse=True)
        return [item[2] for item in ordered]
