"""Tenant-scoped persistence & agent integration for synthetic Traffic Intelligence.

Zero database migrations: reuses existing PostgreSQL `graph_nodes`
(`graph_scope = 'traffic_synthetic'`), `execution_events`, `agent_sessions`,
`task_sessions`, and `memory_records`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.shared.database import (
    AgentSessionRow,
    GraphNodeRow,
    MemoryRecordRow,
    TaskSessionRow,
)
from backend_api.shared.execution_event_repository import ExecutionEventRepository
from backend_api.traffic_intel.models import (
    RULE_VERSION,
    TRAFFIC_GRAPH_SCOPE,
    CorrelationGroup,
    EvidenceRecord,
    NormalizedTrafficEvent,
    SyntheticTrafficEventInput,
    TrafficClassification,
)
from backend_api.traffic_intel.pipeline import (
    classify_events,
    correlate_events,
    normalize_event,
)

_NODE_TYPE = "synthetic_event"


def _row_to_event(row: GraphNodeRow) -> NormalizedTrafficEvent:
    attrs = dict(row.attributes or {})
    return NormalizedTrafficEvent(
        event_id=row.node_key,
        tenant_id=row.tenant_id,
        timestamp=str(attrs["timestamp"]),
        source_id=str(attrs["source_id"]),
        destination_id=str(attrs["destination_id"]),
        protocol_label=str(attrs["protocol_label"]),
        event_category=attrs["event_category"],
        direction=attrs["direction"],
        metadata=dict(attrs.get("metadata") or {}),
        is_synthetic=True,
        provenance=str(attrs.get("provenance") or "synthetic_fixture"),
        scenario=str(attrs.get("scenario") or "manual_synthetic"),
    )


async def ingest_synthetic_events(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    raw_events: list[SyntheticTrafficEventInput],
    actor: str = "operator",
    event_repo: ExecutionEventRepository | None = None,
) -> list[NormalizedTrafficEvent]:
    """Normalize and persist synthetic traffic events for a single tenant."""
    repo = event_repo or ExecutionEventRepository()
    normalized = [normalize_event(ev, tenant_id=tenant_id) for ev in raw_events]
    if not normalized:
        return []

    keys = [e.event_id for e in normalized]
    existing_rows = (
        await db.execute(
            select(GraphNodeRow).where(
                GraphNodeRow.tenant_id == tenant_id,
                GraphNodeRow.graph_scope == TRAFFIC_GRAPH_SCOPE,
                GraphNodeRow.node_key.in_(keys),
            )
        )
    ).scalars().all()
    by_key = {row.node_key: row for row in existing_rows}

    for ev in normalized:
        attrs = {
            "timestamp": ev.timestamp,
            "source_id": ev.source_id,
            "destination_id": ev.destination_id,
            "protocol_label": ev.protocol_label,
            "event_category": ev.event_category,
            "direction": ev.direction,
            "metadata": ev.metadata,
            "is_synthetic": True,
            "provenance": ev.provenance,
            "scenario": ev.scenario,
        }
        label = f"{ev.source_id} -> {ev.destination_id} ({ev.protocol_label})"
        row = by_key.get(ev.event_id)
        if row is None:
            row = GraphNodeRow(
                tenant_id=tenant_id,
                graph_scope=TRAFFIC_GRAPH_SCOPE,
                node_key=ev.event_id,
                node_type=_NODE_TYPE,
                label=label,
                evidence_ids=[ev.event_id],
                attributes=attrs,
            )
            db.add(row)
            by_key[ev.event_id] = row
        else:
            row.label = label
            row.attributes = attrs
            row.evidence_ids = [ev.event_id]

    await db.flush()
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="traffic_intel.synthetic_ingested",
        message=f"Ingested {len(normalized)} synthetic traffic event(s).",
        payload={"count": len(normalized), "is_synthetic": True},
    )
    return normalized


async def load_all_tenant_events(
    db: AsyncSession,
    *,
    tenant_id: UUID,
) -> list[NormalizedTrafficEvent]:
    """Load all persisted synthetic traffic events for a tenant."""
    rows = (
        await db.execute(
            select(GraphNodeRow).where(
                GraphNodeRow.tenant_id == tenant_id,
                GraphNodeRow.graph_scope == TRAFFIC_GRAPH_SCOPE,
                GraphNodeRow.node_type == _NODE_TYPE,
            )
        )
    ).scalars().all()
    events = [_row_to_event(r) for r in rows]
    events.sort(key=lambda e: (e.timestamp, e.event_id), reverse=True)
    return events


async def list_filtered_events(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    q: str = "",
    category: str | None = None,
    protocol: str | None = None,
    source_id: str | None = None,
    destination_id: str | None = None,
    scenario: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    sort_dir: str = "desc",
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[NormalizedTrafficEvent], int]:
    """Filter, sort, and paginate tenant-scoped synthetic events."""
    events = await load_all_tenant_events(db, tenant_id=tenant_id)
    q_l = q.strip().lower()
    src_l = source_id.strip().lower() if source_id else None
    dst_l = destination_id.strip().lower() if destination_id else None
    proto_u = protocol.strip().upper() if protocol else None

    filtered: list[NormalizedTrafficEvent] = []
    for ev in events:
        if category and ev.event_category != category:
            continue
        if proto_u and ev.protocol_label != proto_u:
            continue
        if src_l and src_l not in ev.source_id:
            continue
        if dst_l and dst_l not in ev.destination_id:
            continue
        if scenario and ev.scenario != scenario:
            continue
        if start_time and ev.timestamp < start_time:
            continue
        if end_time and ev.timestamp > end_time:
            continue
        if q_l:
            blob = f"{ev.event_id} {ev.source_id} {ev.destination_id} {ev.protocol_label} {ev.event_category} {ev.provenance} {ev.scenario}".lower()
            if q_l not in blob:
                continue
        filtered.append(ev)

    filtered.sort(key=lambda e: (e.timestamp, e.event_id), reverse=(sort_dir != "asc"))
    total = len(filtered)
    return filtered[offset : offset + limit], total


async def get_event_by_id(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    event_id: str,
) -> NormalizedTrafficEvent | None:
    """Retrieve a single tenant-owned synthetic traffic event."""
    row = (
        await db.execute(
            select(GraphNodeRow).where(
                GraphNodeRow.tenant_id == tenant_id,
                GraphNodeRow.graph_scope == TRAFFIC_GRAPH_SCOPE,
                GraphNodeRow.node_type == _NODE_TYPE,
                GraphNodeRow.node_key == event_id,
            )
        )
    ).scalar_one_or_none()
    return _row_to_event(row) if row is not None else None


async def reset_synthetic_events(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    actor: str = "operator",
    event_repo: ExecutionEventRepository | None = None,
) -> int:
    """Delete only this tenant's synthetic traffic nodes. Preserves immutable execution_events."""
    repo = event_repo or ExecutionEventRepository()
    result = await db.execute(
        delete(GraphNodeRow).where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == TRAFFIC_GRAPH_SCOPE,
            GraphNodeRow.node_type == _NODE_TYPE,
        )
    )
    removed = int(result.rowcount or 0)
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="traffic_intel.synthetic_reset",
        message=f"Removed {removed} synthetic traffic event(s).",
        payload={"removed_count": removed, "is_synthetic": True},
    )
    return removed


async def compute_tenant_intelligence(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    window_seconds: int = 300,
) -> tuple[
    list[NormalizedTrafficEvent],
    list[CorrelationGroup],
    list[TrafficClassification],
    list[EvidenceRecord],
]:
    """Compute correlations, deterministic classifications, and evidence for a tenant."""
    events = await load_all_tenant_events(db, tenant_id=tenant_id)
    correlations = correlate_events(events, window_seconds=window_seconds)
    classifications, evidence = classify_events(events, correlations)
    return events, correlations, classifications, evidence


async def create_traffic_analysis_task(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    actor: str,
    classification_id: str | None = None,
    correlation_id: str | None = None,
    custom_title: str | None = None,
    agent_id: UUID | None = None,
    event_repo: ExecutionEventRepository | None = None,
) -> dict[str, Any]:
    """Create a real PhantomNet task explaining a deterministic synthetic classification.

    Clearly separates deterministic rule output from AI-generated explanations.
    """
    repo = event_repo or ExecutionEventRepository()
    events, correlations, classifications, evidence = await compute_tenant_intelligence(
        db, tenant_id=tenant_id
    )
    target_cls = next((c for c in classifications if c.classification_id == classification_id), None) if classification_id else None
    target_cor = next((g for g in correlations if g.correlation_id == correlation_id), None) if correlation_id else None
    if classification_id and target_cls is None:
        raise LookupError("Synthetic classification not found for tenant.")
    if correlation_id and target_cor is None:
        raise LookupError("Synthetic correlation group not found for tenant.")

    if target_cls is None and target_cor is None and classifications:
        target_cls = classifications[0]

    supporting_ids = (
        target_cls.supporting_event_ids
        if target_cls is not None
        else (target_cor.event_ids if target_cor is not None else [e.event_id for e in events[:5]])
    )
    matched_evidence = [
        evi.model_dump()
        for evi in evidence
        if (target_cls and evi.classification_id == target_cls.classification_id)
        or (target_cor and evi.correlation_id == target_cor.correlation_id)
    ]

    subject = (
        target_cls.label
        if target_cls is not None
        else (target_cor.group_key if target_cor is not None else "synthetic_traffic_overview")
    )
    title = (custom_title or f"Explain synthetic pattern: {subject}").strip()[:256]
    deterministic_summary = (
        target_cls.explanation
        if target_cls is not None
        else (
            target_cor.summary
            if target_cor is not None
            else f"Overview across {len(events)} synthetic traffic events."
        )
    )

    session_row = AgentSessionRow(
        tenant_id=tenant_id,
        title=f"Traffic Intelligence (Synthetic): {subject}"[:256],
        agent_key="traffic_analyst",
        status="active",
        metadata_json={"is_synthetic": True, "rule_version": RULE_VERSION},
    )
    db.add(session_row)
    await db.flush()

    checkpoint_payload: dict[str, Any] = {
        "is_synthetic": True,
        "analysis_mode": "deterministic_rule_input_for_agent",
        "rule_version": RULE_VERSION,
        "classification": target_cls.model_dump() if target_cls else None,
        "correlation": target_cor.model_dump() if target_cor else None,
        "supporting_event_ids": supporting_ids,
        "evidence": matched_evidence,
    }
    if agent_id is not None:
        checkpoint_payload["requested_agent_id"] = str(agent_id)

    task_row = TaskSessionRow(
        tenant_id=tenant_id,
        agent_session_id=session_row.id,
        title=title,
        summary=(
            f"[SYNTHETIC DATA — NOT REAL NETWORK TRAFFIC]\n"
            f"Deterministic rule finding ({RULE_VERSION}): {deterministic_summary}\n"
            f"Supporting events: {', '.join(supporting_ids[:10])}"
        ),
        status="created",
        progress=0,
        checkpoint=checkpoint_payload,
    )
    db.add(task_row)
    await db.flush()

    # Persist concise summary in tenant memory for downstream agent reuse
    mem_row = MemoryRecordRow(
        tenant_id=tenant_id,
        source_session_id=session_row.id,
        memory_type="episodic",
        title=f"Synthetic Traffic Summary: {subject}"[:120],
        content=(
            f"Rule ({RULE_VERSION}) classified synthetic observation '{subject}': "
            f"{deterministic_summary} Supporting event IDs: {', '.join(supporting_ids[:10])}."
        ),
        tags=["traffic_intel", "synthetic", "evidence"],
        confidence=float(target_cls.rule_score) if target_cls else 0.5,
    )
    db.add(mem_row)
    await db.flush()

    await repo.append_event(
        db,
        tenant_id=tenant_id,
        task_id=task_row.id,
        session_id=session_row.id,
        actor=actor,
        action="traffic_intel.analysis_created",
        message=f"Created analysis task for synthetic observation '{subject}'.",
        payload={
            "is_synthetic": True,
            "rule_version": RULE_VERSION,
            "classification_id": target_cls.classification_id if target_cls else None,
            "correlation_id": target_cor.correlation_id if target_cor else None,
            "supporting_event_count": len(supporting_ids),
            "memory_id": str(mem_row.id),
        },
    )

    return {
        "task_id": str(task_row.id),
        "session_id": str(session_row.id),
        "memory_id": str(mem_row.id),
        "status": task_row.status,
        "title": task_row.title,
        "is_synthetic": True,
        "deterministic_summary": deterministic_summary,
        "explanation_source": "deterministic_rule_summary",
        "supporting_event_ids": supporting_ids,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
