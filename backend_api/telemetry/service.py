"""Bounded, idempotent telemetry ingestion and query service (zero migrations)."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.shared.database import GraphNodeRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository
from backend_api.telemetry.models import (
    TELEMETRY_GRAPH_SCOPE,
    TELEMETRY_SCHEMA_VERSION,
    NormalizedTelemetryEvent,
    TelemetryEventInput,
)
from backend_api.telemetry.registry import get_telemetry_provider

_NODE_TYPE = "telemetry_event"


def _to_utc_iso(value: str | datetime) -> str:
    if isinstance(value, datetime):
        dt = value
    else:
        raw = str(value).strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _dedup_key(tenant_id: UUID, event_ts: str, src: str, dst: str, proto: str, cat: str) -> str:
    raw = f"{tenant_id}|{event_ts}|{src}|{dst}|{proto}|{cat}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def _row_to_event(row: GraphNodeRow) -> NormalizedTelemetryEvent:
    a = dict(row.attributes or {})
    return NormalizedTelemetryEvent(
        event_id=row.node_key,
        tenant_id=row.tenant_id,
        provider_id=str(a.get("provider_id", "fixture-synthetic-provider")),
        event_timestamp=str(a["event_timestamp"]),
        ingested_at=str(a["ingested_at"]),
        schema_version=str(a.get("schema_version", TELEMETRY_SCHEMA_VERSION)),
        source_id=str(a["source_id"]),
        destination_id=str(a["destination_id"]),
        protocol_label=str(a["protocol_label"]),
        event_category=str(a["event_category"]),
        direction=a["direction"],
        data_origin=a["data_origin"],
        provenance=str(a["provenance"]),
        dedup_key=str(a["dedup_key"]),
        metadata=dict(a.get("metadata") or {}),
    )


async def ingest_telemetry_batch(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    raw_events: list[dict[str, Any]],
    actor: str,
    event_repo: ExecutionEventRepository | None = None,
) -> dict[str, Any]:
    """Validate, normalize, deduplicate, and persist a bounded batch of telemetry events."""
    repo = event_repo or ExecutionEventRepository()
    existing_rows = (
        await db.execute(
            select(GraphNodeRow).where(
                GraphNodeRow.tenant_id == tenant_id,
                GraphNodeRow.graph_scope == TELEMETRY_GRAPH_SCOPE,
                GraphNodeRow.node_type == _NODE_TYPE,
            )
        )
    ).scalars().all()
    existing_dedup = {str((r.attributes or {}).get("dedup_key")) for r in existing_rows}

    accepted: list[dict[str, Any]] = []
    duplicates: list[dict[str, str]] = []
    rejected: list[dict[str, Any]] = []
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    for idx, raw in enumerate(raw_events):
        try:
            parsed = TelemetryEventInput.model_validate(raw)
        except ValidationError as exc:
            rejected.append({"index": idx, "reason": "schema_validation_failed", "details": exc.errors()[:2]})
            continue

        provider = get_telemetry_provider(parsed.provider_id)
        if provider is None:
            rejected.append({"index": idx, "reason": f"unknown_provider:{parsed.provider_id}"})
            continue
        if not provider.configured:
            rejected.append({"index": idx, "reason": f"provider_not_configured:{parsed.provider_id}"})
            continue

        try:
            ev_ts = _to_utc_iso(parsed.timestamp)
        except Exception:
            rejected.append({"index": idx, "reason": "invalid_timestamp"})
            continue

        src = parsed.source_id.strip().lower()
        dst = parsed.destination_id.strip().lower()
        proto = parsed.protocol_label.strip().upper()
        cat = parsed.event_category.strip().lower()
        dkey = _dedup_key(tenant_id, ev_ts, src, dst, proto, cat)
        if dkey in existing_dedup:
            duplicates.append({"index": str(idx), "dedup_key": dkey, "reason": "duplicate_event"})
            continue

        ev_id = parsed.event_id.strip() if parsed.event_id else f"tel-{dkey}"
        norm = NormalizedTelemetryEvent(
            event_id=ev_id,
            tenant_id=tenant_id,
            provider_id=provider.provider_id,
            event_timestamp=ev_ts,
            ingested_at=now_iso,
            schema_version=TELEMETRY_SCHEMA_VERSION,
            source_id=src,
            destination_id=dst,
            protocol_label=proto,
            event_category=cat,
            direction=parsed.direction,
            data_origin=provider.data_origin,
            provenance=parsed.provenance.strip(),
            dedup_key=dkey,
            metadata=dict(parsed.metadata or {}),
        )
        row = GraphNodeRow(
            tenant_id=tenant_id,
            graph_scope=TELEMETRY_GRAPH_SCOPE,
            node_key=norm.event_id,
            node_type=_NODE_TYPE,
            label=f"{src} -> {dst} ({proto})",
            evidence_ids=[norm.event_id],
            attributes={
                "provider_id": norm.provider_id,
                "event_timestamp": norm.event_timestamp,
                "ingested_at": norm.ingested_at,
                "schema_version": norm.schema_version,
                "source_id": norm.source_id,
                "destination_id": norm.destination_id,
                "protocol_label": norm.protocol_label,
                "event_category": norm.event_category,
                "direction": norm.direction,
                "data_origin": norm.data_origin,
                "provenance": norm.provenance,
                "dedup_key": norm.dedup_key,
                "metadata": norm.metadata,
            },
        )
        db.add(row)
        existing_dedup.add(dkey)
        accepted.append(norm.model_dump(mode="json"))

    await db.flush()
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="telemetry.batch_ingested",
        message=f"Telemetry ingest: accepted={len(accepted)}, duplicates={len(duplicates)}, rejected={len(rejected)}.",
        payload={
            "accepted": len(accepted),
            "duplicates": len(duplicates),
            "rejected": len(rejected),
        },
    )
    return {
        "schema_version": TELEMETRY_SCHEMA_VERSION,
        "accepted_count": len(accepted),
        "duplicate_count": len(duplicates),
        "rejected_count": len(rejected),
        "accepted": accepted,
        "duplicates": duplicates,
        "rejected": rejected,
    }


async def list_telemetry_events(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    q: str = "",
    data_origin: str | None = None,
    provider_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[NormalizedTelemetryEvent], int]:
    rows = (
        await db.execute(
            select(GraphNodeRow).where(
                GraphNodeRow.tenant_id == tenant_id,
                GraphNodeRow.graph_scope == TELEMETRY_GRAPH_SCOPE,
                GraphNodeRow.node_type == _NODE_TYPE,
            )
        )
    ).scalars().all()
    q_l = q.strip().lower()
    events = []
    for row in rows:
        ev = _row_to_event(row)
        if data_origin and ev.data_origin != data_origin:
            continue
        if provider_id and ev.provider_id != provider_id:
            continue
        if q_l and q_l not in f"{ev.event_id} {ev.source_id} {ev.destination_id} {ev.protocol_label} {ev.provenance}".lower():
            continue
        events.append(ev)
    events.sort(key=lambda e: (e.event_timestamp, e.event_id), reverse=True)
    return events[offset : offset + limit], len(events)
