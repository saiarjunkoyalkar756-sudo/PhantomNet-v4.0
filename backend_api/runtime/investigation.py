"""Phase X: Autonomous Investigation Workspace (Simulation-Only, Evidence-First).

Reuses `GraphNodeRow` (`graph_scope="investigation"`) and append-only
`ExecutionEventRepository` — zero database migrations required.

Strictly separates verified facts from AI-generated hypotheses, tracks
uncertainty/confidence and evidence provenance, and enforces tenant isolation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.runtime.observability import ensure_trace_id, scrub_trace_payload
from backend_api.shared.database import ExecutionEventRow, GraphNodeRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository

INVESTIGATION_GRAPH_SCOPE = "investigation"
_INVESTIGATION_NODE_TYPE = "investigation_case"

INVESTIGATION_STATUSES: frozenset[str] = frozenset(
    {"open", "in_review", "awaiting_approval", "closed", "archived"}
)
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "open": frozenset({"in_review", "awaiting_approval", "closed", "archived"}),
    "in_review": frozenset({"open", "awaiting_approval", "closed", "archived"}),
    "awaiting_approval": frozenset({"in_review", "closed", "archived"}),
    "closed": frozenset({"in_review", "archived"}),
    "archived": frozenset(),
}
SEVERITY_LEVELS: frozenset[str] = frozenset({"low", "medium", "high", "critical"})
ENTRY_KINDS: frozenset[str] = frozenset({"verified_fact", "ai_hypothesis"})


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class InvestigationError(ValueError):
    """Raised on invalid investigation inputs or disallowed state transitions."""


def _serialize_row(row: GraphNodeRow) -> dict[str, Any]:
    attrs = dict(row.attributes or {})
    return {
        "investigation_id": str(attrs.get("investigation_id") or row.id),
        "title": row.label,
        "summary": str(attrs.get("summary") or ""),
        "status": str(attrs.get("status") or "open"),
        "severity": str(attrs.get("severity") or "medium"),
        "trace_id": str(attrs.get("trace_id") or ""),
        "scenario_id": attrs.get("scenario_id"),
        "task_id": attrs.get("task_id"),
        "evidence_refs": list(row.evidence_ids or []),
        "verified_facts": list(attrs.get("verified_facts") or []),
        "ai_hypotheses": list(attrs.get("ai_hypotheses") or []),
        "uncertainty_summary": str(attrs.get("uncertainty_summary") or ""),
        "is_synthetic": True,
        "simulation_only": True,
        "enforcement_executed": False,
        "created_by": str(attrs.get("created_by") or "operator"),
        "created_at": attrs.get("created_at") or (row.created_at.isoformat() if row.created_at else None),
        "updated_at": attrs.get("updated_at") or (row.updated_at.isoformat() if row.updated_at else None),
    }


async def _load_investigation_row(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    investigation_id: str,
) -> GraphNodeRow:
    clean_id = str(investigation_id or "").strip()
    stmt = select(GraphNodeRow).where(
        GraphNodeRow.tenant_id == tenant_id,
        GraphNodeRow.graph_scope == INVESTIGATION_GRAPH_SCOPE,
        GraphNodeRow.node_type == _INVESTIGATION_NODE_TYPE,
        GraphNodeRow.node_key == f"inv:{clean_id}",
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    if row is None:
        raise LookupError(f"Investigation '{clean_id}' not found in tenant scope.")
    return row


async def create_investigation(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    title: str,
    summary: str = "",
    severity: str = "medium",
    trace_id: str | None = None,
    scenario_id: str | None = None,
    task_id: str | None = None,
    evidence_refs: list[str] | None = None,
    actor: str = "operator",
) -> dict[str, Any]:
    clean_title = (title or "").strip()
    if not clean_title:
        raise InvestigationError("Investigation title is required.")
    sev = (severity or "medium").strip().lower()
    if sev not in SEVERITY_LEVELS:
        raise InvestigationError(f"Invalid severity '{sev}'. Allowed: {sorted(SEVERITY_LEVELS)}")

    inv_id = f"inv-{uuid4().hex[:12]}"
    resolved_trace = ensure_trace_id(trace_id)
    now = _utc_iso()
    clean_refs = sorted({str(ref).strip() for ref in (evidence_refs or []) if str(ref).strip()})

    attrs = scrub_trace_payload(
        {
            "investigation_id": inv_id,
            "summary": (summary or "").strip()[:2000],
            "status": "open",
            "severity": sev,
            "trace_id": resolved_trace,
            "scenario_id": (scenario_id or "").strip() or None,
            "task_id": (task_id or "").strip() or None,
            "verified_facts": [],
            "ai_hypotheses": [],
            "uncertainty_summary": "Pending analyst and evidence review.",
            "is_synthetic": True,
            "simulation_only": True,
            "enforcement_executed": False,
            "created_by": actor,
            "created_at": now,
            "updated_at": now,
        }
    )

    row = GraphNodeRow(
        tenant_id=tenant_id,
        graph_scope=INVESTIGATION_GRAPH_SCOPE,
        node_key=f"inv:{inv_id}",
        node_type=_INVESTIGATION_NODE_TYPE,
        label=clean_title[:256],
        evidence_ids=clean_refs,
        attributes=attrs,
    )
    db.add(row)
    await db.flush()

    repo = ExecutionEventRepository()
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="investigation.created",
        message=f"Opened investigation {inv_id}: {clean_title[:120]}",
        task_id=UUID(task_id) if task_id and _is_uuid(task_id) else None,
        payload=scrub_trace_payload(
            {
                "investigation_id": inv_id,
                "trace_id": resolved_trace,
                "severity": sev,
                "evidence_count": len(clean_refs),
                "simulation_only": True,
            }
        ),
    )
    await db.flush()
    return _serialize_row(row)


def _is_uuid(value: str) -> bool:
    try:
        UUID(str(value))
        return True
    except ValueError:
        return False


async def list_investigations(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    status_filter: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    stmt = (
        select(GraphNodeRow)
        .where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == INVESTIGATION_GRAPH_SCOPE,
            GraphNodeRow.node_type == _INVESTIGATION_NODE_TYPE,
        )
        .order_by(GraphNodeRow.updated_at.desc())
        .limit(max(1, min(limit, 250)))
    )
    rows = (await db.execute(stmt)).scalars().all()
    items = [_serialize_row(r) for r in rows]
    if status_filter:
        sf = status_filter.strip().lower()
        items = [i for i in items if i["status"] == sf]
    return items


async def get_investigation(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    investigation_id: str,
    include_timeline: bool = True,
) -> dict[str, Any]:
    row = await _load_investigation_row(db, tenant_id=tenant_id, investigation_id=investigation_id)
    data = _serialize_row(row)
    if include_timeline:
        ev_stmt = (
            select(ExecutionEventRow)
            .where(ExecutionEventRow.tenant_id == tenant_id)
            .order_by(ExecutionEventRow.created_at.desc())
            .limit(100)
        )
        events = (await db.execute(ev_stmt)).scalars().all()
        target_trace = data.get("trace_id")
        target_inv = data["investigation_id"]
        timeline = []
        for ev in events:
            payload = dict(ev.payload or {})
            if payload.get("investigation_id") == target_inv or (
                target_trace and payload.get("trace_id") == target_trace
            ):
                timeline.append(
                    {
                        "id": str(ev.id),
                        "action": ev.action,
                        "actor": ev.actor,
                        "message": ev.message,
                        "level": ev.level,
                        "payload": scrub_trace_payload(payload),
                        "created_at": ev.created_at.isoformat() if ev.created_at else None,
                    }
                )
        data["timeline"] = timeline
    return data


async def add_investigation_entry(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    investigation_id: str,
    kind: str,
    statement: str,
    confidence: float = 0.5,
    uncertainty: str = "",
    evidence_refs: list[str] | None = None,
    provenance: str = "analyst",
    actor: str = "operator",
) -> dict[str, Any]:
    clean_kind = (kind or "").strip().lower()
    if clean_kind not in ENTRY_KINDS:
        raise InvestigationError(f"Invalid entry kind '{clean_kind}'. Allowed: {sorted(ENTRY_KINDS)}")
    clean_stmt = (statement or "").strip()
    if not clean_stmt:
        raise InvestigationError("Entry statement is required.")
    conf = float(confidence)
    if not (0.0 <= conf <= 1.0):
        raise InvestigationError("confidence must be between 0.0 and 1.0.")

    row = await _load_investigation_row(db, tenant_id=tenant_id, investigation_id=investigation_id)
    attrs = dict(row.attributes or {})
    clean_refs = sorted({str(r).strip() for r in (evidence_refs or []) if str(r).strip()})

    entry = scrub_trace_payload(
        {
            "entry_id": f"ent-{uuid4().hex[:10]}",
            "kind": clean_kind,
            "statement": clean_stmt[:1500],
            "confidence": round(conf, 4),
            "uncertainty": (uncertainty or "").strip()[:500],
            "evidence_refs": clean_refs,
            "provenance": (provenance or "analyst").strip()[:128],
            "created_by": actor,
            "created_at": _utc_iso(),
        }
    )

    bucket = "verified_facts" if clean_kind == "verified_fact" else "ai_hypotheses"
    entries = list(attrs.get(bucket) or [])
    entries.append(entry)
    attrs[bucket] = entries
    attrs["updated_at"] = _utc_iso()
    row.attributes = attrs

    merged_refs = sorted({*(row.evidence_ids or []), *clean_refs})
    row.evidence_ids = merged_refs
    row.updated_at = datetime.now(timezone.utc)
    await db.flush()

    repo = ExecutionEventRepository()
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action=f"investigation.{clean_kind}_added",
        message=f"Added {clean_kind} to {investigation_id}",
        payload=scrub_trace_payload(
            {
                "investigation_id": investigation_id,
                "trace_id": attrs.get("trace_id"),
                "entry_id": entry["entry_id"],
                "confidence": entry["confidence"],
            }
        ),
    )
    await db.flush()
    return _serialize_row(row)


async def transition_investigation_status(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    investigation_id: str,
    new_status: str,
    comment: str = "",
    actor: str = "operator",
) -> dict[str, Any]:
    target = (new_status or "").strip().lower()
    if target not in INVESTIGATION_STATUSES:
        raise InvestigationError(f"Invalid status '{target}'. Allowed: {sorted(INVESTIGATION_STATUSES)}")

    row = await _load_investigation_row(db, tenant_id=tenant_id, investigation_id=investigation_id)
    attrs = dict(row.attributes or {})
    current = str(attrs.get("status") or "open")
    if target == current:
        return _serialize_row(row)
    if target not in ALLOWED_TRANSITIONS.get(current, frozenset()):
        raise InvestigationError(f"Transition '{current}' -> '{target}' is not allowed.")

    attrs["status"] = target
    attrs["updated_at"] = _utc_iso()
    row.attributes = attrs
    row.updated_at = datetime.now(timezone.utc)
    await db.flush()

    repo = ExecutionEventRepository()
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="investigation.status_changed",
        message=f"Investigation {investigation_id}: {current} -> {target}",
        payload=scrub_trace_payload(
            {
                "investigation_id": investigation_id,
                "trace_id": attrs.get("trace_id"),
                "from_status": current,
                "to_status": target,
                "comment": (comment or "").strip()[:500],
            }
        ),
    )
    await db.flush()
    return _serialize_row(row)
