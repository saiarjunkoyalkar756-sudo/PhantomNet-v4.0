"""Tenant-scoped Decision Governance store (zero migrations).

Reuses PostgreSQL `graph_nodes` (`graph_scope = 'governance_decisions'`,
`node_type = 'decision'`) and append-only `execution_events`.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.governance.models import (
    GOVERNANCE_GRAPH_SCOPE,
    DecisionConflictError,
    DecisionCreateRequest,
    SelfApprovalForbiddenError,
    validate_decision_transition,
)
from backend_api.governance.policy import evaluate_decision_policy
from backend_api.governance.simulator import run_simulated_response
from backend_api.shared.database import GraphNodeRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository

_NODE_TYPE = "decision"


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    raw = ts[:-1] + "+00:00" if ts.endswith("Z") else ts
    dt = datetime.fromisoformat(raw)
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _serialize(row: GraphNodeRow) -> dict[str, Any]:
    attrs = dict(row.attributes or {})
    return {
        "decision_id": row.node_key,
        "title": row.label,
        "description": attrs.get("description", ""),
        "category": attrs.get("category", "traffic_review"),
        "status": attrs.get("status", "proposed"),
        "confidence": float(attrs.get("confidence", 0.5)),
        "is_synthetic": bool(attrs.get("is_synthetic", True)),
        "proposed_by": attrs.get("proposed_by", "unknown"),
        "proposed_by_agent": bool(attrs.get("proposed_by_agent", False)),
        "source_task_id": attrs.get("source_task_id"),
        "source_agent_id": attrs.get("source_agent_id"),
        "evidence_refs": list(row.evidence_ids or []),
        "policy_evaluation": attrs.get("policy_evaluation"),
        "reviewer": attrs.get("reviewer"),
        "review_comment": attrs.get("review_comment"),
        "clarification_note": attrs.get("clarification_note"),
        "simulation": attrs.get("simulation"),
        "history": list(attrs.get("history") or []),
        "version": int(attrs.get("version", 1)),
        "expires_at": attrs.get("expires_at"),
        "created_at": attrs.get("created_at"),
        "updated_at": attrs.get("updated_at"),
    }


async def _get_row(db: AsyncSession, *, tenant_id: UUID, decision_id: str) -> GraphNodeRow:
    row = (
        await db.execute(
            select(GraphNodeRow).where(
                GraphNodeRow.tenant_id == tenant_id,
                GraphNodeRow.graph_scope == GOVERNANCE_GRAPH_SCOPE,
                GraphNodeRow.node_type == _NODE_TYPE,
                GraphNodeRow.node_key == decision_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise LookupError("Decision not found for tenant.")
    return row


def _check_expiration(row: GraphNodeRow) -> bool:
    attrs = dict(row.attributes or {})
    if attrs.get("status") not in {"proposed", "evaluating", "awaiting_approval"}:
        return False
    exp = _parse_iso(attrs.get("expires_at"))
    if exp is not None and exp <= datetime.now(timezone.utc):
        now = _now_iso()
        history = list(attrs.get("history") or [])
        history.append({"event": "expired", "actor": "system", "at": now, "note": "Decision expired before review."})
        attrs["status"] = "expired"
        attrs["updated_at"] = now
        attrs["version"] = int(attrs.get("version", 1)) + 1
        attrs["history"] = history
        row.attributes = attrs
        return True
    return False


def _check_version(attrs: dict[str, Any], expected_version: int | None) -> None:
    if expected_version is not None and int(attrs.get("version", 1)) != expected_version:
        raise DecisionConflictError(
            f"Decision version conflict: expected {expected_version}, current is {attrs.get('version', 1)}."
        )


async def create_decision(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    body: DecisionCreateRequest,
    actor: str,
    event_repo: ExecutionEventRepository | None = None,
) -> dict[str, Any]:
    repo = event_repo or ExecutionEventRepository()
    now = _now_iso()
    decision_id = f"dec-{uuid4().hex[:12]}"
    expires_iso = (
        body.expires_at.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        if body.expires_at is not None
        else None
    )
    attrs = {
        "description": body.description.strip(),
        "category": body.category,
        "status": "proposed",
        "confidence": float(body.confidence),
        "is_synthetic": bool(body.is_synthetic),
        "proposed_by": actor,
        "proposed_by_agent": bool(body.proposed_by_agent),
        "source_task_id": str(body.source_task_id) if body.source_task_id else None,
        "source_agent_id": str(body.source_agent_id) if body.source_agent_id else None,
        "policy_evaluation": None,
        "reviewer": None,
        "review_comment": None,
        "clarification_note": None,
        "simulation": None,
        "version": 1,
        "expires_at": expires_iso,
        "created_at": now,
        "updated_at": now,
        "history": [{"event": "proposed", "actor": actor, "at": now, "note": "Decision proposal created."}],
    }
    row = GraphNodeRow(
        tenant_id=tenant_id,
        graph_scope=GOVERNANCE_GRAPH_SCOPE,
        node_key=decision_id,
        node_type=_NODE_TYPE,
        label=body.title.strip(),
        evidence_ids=list(dict.fromkeys(body.evidence_refs)),
        attributes=attrs,
    )
    db.add(row)
    await db.flush()
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        task_id=body.source_task_id,
        actor=actor,
        action="decision.proposed",
        message=f"Proposed decision '{row.label}'.",
        payload={"decision_id": decision_id, "category": body.category, "is_synthetic": bool(body.is_synthetic)},
    )
    return _serialize(row)


async def evaluate_decision(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    decision_id: str,
    actor: str,
    event_repo: ExecutionEventRepository | None = None,
) -> dict[str, Any]:
    repo = event_repo or ExecutionEventRepository()
    row = await _get_row(db, tenant_id=tenant_id, decision_id=decision_id)
    if _check_expiration(row):
        await db.flush()
        return _serialize(row)

    attrs = dict(row.attributes or {})
    cur = attrs.get("status", "proposed")
    validate_decision_transition(cur, "evaluating")

    evaluation = evaluate_decision_policy(
        category=attrs.get("category", "traffic_review"),
        confidence=float(attrs.get("confidence", 0.5)),
        evidence_refs=list(row.evidence_ids or []),
        is_synthetic=bool(attrs.get("is_synthetic", True)),
    )
    next_status = (
        "rejected"
        if evaluation.result == "denied"
        else ("awaiting_approval" if evaluation.result == "require_approval" else "approved")
    )
    validate_decision_transition("evaluating", next_status)

    now = _now_iso()
    history = list(attrs.get("history") or [])
    history.append(
        {
            "event": f"evaluated:{evaluation.result}",
            "actor": actor,
            "at": now,
            "note": evaluation.explanation,
        }
    )
    attrs["policy_evaluation"] = evaluation.model_dump()
    attrs["status"] = next_status
    attrs["updated_at"] = now
    attrs["version"] = int(attrs.get("version", 1)) + 1
    attrs["history"] = history
    row.attributes = attrs
    await db.flush()

    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="decision.evaluated",
        message=f"Policy evaluation for '{row.label}': {evaluation.result} -> {next_status}.",
        payload={"decision_id": decision_id, "policy_id": evaluation.policy_id, "result": evaluation.result},
    )
    return _serialize(row)


async def review_decision(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    decision_id: str,
    action: str,  # approve | reject | clarify | cancel
    actor: str,
    comment: str = "",
    expected_version: int | None = None,
    actor_is_agent: bool = False,
    event_repo: ExecutionEventRepository | None = None,
) -> dict[str, Any]:
    repo = event_repo or ExecutionEventRepository()
    row = await _get_row(db, tenant_id=tenant_id, decision_id=decision_id)
    if _check_expiration(row):
        await db.flush()
        raise DecisionConflictError("Decision has expired and can no longer be reviewed.")

    attrs = dict(row.attributes or {})
    _check_version(attrs, expected_version)
    cur = attrs.get("status", "proposed")

    if action == "approve":
        if cur == "approved" or cur == "simulated" or cur == "completed":
            raise DecisionConflictError("Decision has already been approved.")
        if actor_is_agent or attrs.get("proposed_by_agent") and actor == attrs.get("proposed_by"):
            raise SelfApprovalForbiddenError("AI agents cannot approve their own pending decisions.")
        target = "approved"
    elif action == "reject":
        target = "rejected"
    elif action == "clarify":
        target = "awaiting_approval"
    elif action == "cancel":
        target = "cancelled"
    else:
        raise ValueError(f"Unsupported review action '{action}'.")

    validate_decision_transition(cur, target)
    now = _now_iso()
    history = list(attrs.get("history") or [])
    history.append({"event": action, "actor": actor, "at": now, "note": comment.strip() or action})

    attrs["status"] = target
    attrs["reviewer"] = actor
    if action == "clarify":
        attrs["clarification_note"] = comment.strip()
    else:
        attrs["review_comment"] = comment.strip()
    attrs["updated_at"] = now
    attrs["version"] = int(attrs.get("version", 1)) + 1
    attrs["history"] = history
    row.attributes = attrs
    await db.flush()

    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action=f"decision.{action}",
        message=f"Reviewer '{actor}' performed '{action}' on decision '{row.label}'.",
        payload={"decision_id": decision_id, "status": target, "comment": comment.strip()[:300]},
    )
    return _serialize(row)


async def simulate_decision(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    decision_id: str,
    actor: str,
    event_repo: ExecutionEventRepository | None = None,
) -> dict[str, Any]:
    repo = event_repo or ExecutionEventRepository()
    row = await _get_row(db, tenant_id=tenant_id, decision_id=decision_id)
    attrs = dict(row.attributes or {})
    cur = attrs.get("status", "proposed")
    validate_decision_transition(cur, "simulated")

    sim = run_simulated_response(
        category=attrs.get("category", "traffic_review"),
        title=row.label,
        evidence_count=len(row.evidence_ids or []),
    )
    now = _now_iso()
    history = list(attrs.get("history") or [])
    history.append({"event": "simulated", "actor": actor, "at": now, "note": sim.explanation})

    attrs["simulation"] = sim.model_dump()
    attrs["status"] = "simulated"
    attrs["updated_at"] = now
    attrs["version"] = int(attrs.get("version", 1)) + 1
    attrs["history"] = history
    row.attributes = attrs
    await db.flush()

    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="decision.simulated",
        message=f"Simulated outcome for '{row.label}': {sim.outcome} (is_simulated=true).",
        payload={"decision_id": decision_id, "outcome": sim.outcome, "is_simulated": True},
    )
    return _serialize(row)


async def list_decisions(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    q: str = "",
    status: str | None = None,
    category: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    rows = (
        await db.execute(
            select(GraphNodeRow).where(
                GraphNodeRow.tenant_id == tenant_id,
                GraphNodeRow.graph_scope == GOVERNANCE_GRAPH_SCOPE,
                GraphNodeRow.node_type == _NODE_TYPE,
            )
        )
    ).scalars().all()
    items = []
    q_l = q.strip().lower()
    for row in rows:
        _check_expiration(row)
        data = _serialize(row)
        if status and data["status"] != status:
            continue
        if category and data["category"] != category:
            continue
        if q_l:
            blob = f"{data['decision_id']} {data['title']} {data['description']} {data['category']}".lower()
            if q_l not in blob:
                continue
        items.append(data)
    items.sort(key=lambda x: (x.get("updated_at") or "", x["decision_id"]), reverse=True)
    return items[offset : offset + limit], len(items)


async def get_decision(db: AsyncSession, *, tenant_id: UUID, decision_id: str) -> dict[str, Any]:
    row = await _get_row(db, tenant_id=tenant_id, decision_id=decision_id)
    _check_expiration(row)
    return _serialize(row)


async def get_governance_overview(db: AsyncSession, *, tenant_id: UUID) -> dict[str, Any]:
    items, _ = await list_decisions(db, tenant_id=tenant_id, limit=200, offset=0)
    by_status = dict(Counter(i["status"] for i in items))
    return {
        "total_decisions": len(items),
        "pending_reviews": by_status.get("awaiting_approval", 0),
        "approved": by_status.get("approved", 0) + by_status.get("simulated", 0) + by_status.get("completed", 0),
        "rejected": by_status.get("rejected", 0),
        "simulated_outcomes": sum(1 for i in items if i.get("simulation") is not None),
        "by_status": by_status,
        "recent_activity": items[:10],
        "simulation_only": True,
    }
