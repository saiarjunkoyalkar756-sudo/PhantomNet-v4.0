"""Unified Evidence Explorer — reference-based projection across existing PostgreSQL records.

Connects synthetic traffic events, correlations, classifications, agent tasks,
execution events, memory records, and human interactions without duplicating
underlying data or introducing schema migrations.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.shared.database import (
    ExecutionEventRow,
    HumanInteractionRow,
    MemoryRecordRow,
    TaskSessionRow,
)
from backend_api.traffic_intel.store import compute_tenant_intelligence
from backend_api.telemetry.models import NormalizedTelemetryEvent
from backend_api.telemetry.service import list_telemetry_events
from backend_api.detection.service import list_findings

EVIDENCE_TYPES = frozenset(
    {
        "synthetic_event",
        "correlation",
        "classification",
        "agent_task",
        "execution_event",
        "memory_record",
        "human_interaction",
        "telemetry_event",
        "detection_finding",
    }
)


def _iso(dt: datetime | None) -> str:
    if dt is None:
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    aware = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    return aware.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _integrity_hash(*parts: str) -> str:
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:24]
    return f"sha256:{digest}"


def _eid(evidence_type: str, source_ref: str) -> str:
    return f"{evidence_type}:{source_ref}"


async def build_evidence_index(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    window_seconds: int = 300,
    max_per_table: int = 100,
) -> list[dict[str, Any]]:
    """Build a tenant-scoped unified evidence list by referencing existing records."""
    items: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}

    def add_item(item: dict[str, Any]) -> None:
        items.append(item)
        by_id[item["evidence_id"]] = item

    def link(src_id: str, dst_id: str, relation: str, label: str = "") -> None:
        src = by_id.get(src_id)
        if src is None:
            return
        refs = src["related_refs"]
        if any(r["evidence_id"] == dst_id and r["relation"] == relation for r in refs):
            return
        refs.append(
            {
                "evidence_id": dst_id,
                "evidence_type": dst_id.split(":", 1)[0],
                "relation": relation,
                "label": label or relation,
            }
        )

    # 1. Synthetic Traffic Intelligence (events, correlations, classifications)
    t_events, t_correlations, t_classifications, _ = await compute_tenant_intelligence(
        db, tenant_id=tenant_id, window_seconds=window_seconds
    )

    for ev in t_events[:max_per_table]:
        eid = _eid("synthetic_event", ev.event_id)
        add_item(
            {
                "evidence_id": eid,
                "evidence_type": "synthetic_event",
                "source_ref": ev.event_id,
                "title": f"{ev.source_id} -> {ev.destination_id} ({ev.protocol_label})",
                "description": f"Normalized synthetic {ev.event_category} event ({ev.direction}).",
                "timestamp": ev.timestamp,
                "provenance": ev.provenance,
                "is_synthetic": True,
                "integrity_hash": _integrity_hash("synthetic_event", str(tenant_id), ev.event_id, ev.timestamp),
                "route": "/traffic-intelligence",
                "related_refs": [],
                "metadata": {
                    "source_id": ev.source_id,
                    "destination_id": ev.destination_id,
                    "protocol_label": ev.protocol_label,
                    "scenario": ev.scenario,
                },
            }
        )

    for cor in t_correlations[:max_per_table]:
        cid = _eid("correlation", cor.correlation_id)
        add_item(
            {
                "evidence_id": cid,
                "evidence_type": "correlation",
                "source_ref": cor.correlation_id,
                "title": f"Correlation: {cor.group_key}",
                "description": cor.summary,
                "timestamp": cor.window_end,
                "provenance": f"rule:correlation:{cor.group_by}",
                "is_synthetic": True,
                "integrity_hash": _integrity_hash("correlation", str(tenant_id), cor.correlation_id, cor.window_end),
                "route": "/traffic-intelligence",
                "related_refs": [],
                "metadata": {"group_by": cor.group_by, "event_count": cor.event_count},
            }
        )
        for ev_id in cor.event_ids:
            target = _eid("synthetic_event", ev_id)
            if target in by_id:
                link(cid, target, "groups_event", "groups")

    for cls in t_classifications[:max_per_table]:
        clid = _eid("classification", cls.classification_id)
        add_item(
            {
                "evidence_id": clid,
                "evidence_type": "classification",
                "source_ref": cls.classification_id,
                "title": f"Classification: {cls.label}",
                "description": cls.explanation,
                "timestamp": cls.timestamp,
                "provenance": f"rule:{cls.rule_version}",
                "is_synthetic": True,
                "integrity_hash": _integrity_hash("classification", str(tenant_id), cls.classification_id, cls.rule_version),
                "route": "/traffic-intelligence",
                "related_refs": [],
                "metadata": {"label": cls.label, "rule_score": cls.rule_score, "rule_version": cls.rule_version},
            }
        )
        if cls.correlation_id:
            cor_eid = _eid("correlation", cls.correlation_id)
            if cor_eid in by_id:
                link(clid, cor_eid, "derived_from_correlation", "derived from")
        for ev_id in cls.supporting_event_ids:
            ev_eid = _eid("synthetic_event", ev_id)
            if ev_eid in by_id:
                link(clid, ev_eid, "supported_by_event", "supported by")

    # 2. Telemetry events (Phase H)
    tel_events, tel_total = await list_telemetry_events(db, tenant_id=tenant_id, limit=max_per_table, offset=0)
    for ev in tel_events[:max_per_table]:
        eid = _eid("telemetry_event", ev.event_id)
        add_item(
            {
                "evidence_id": eid,
                "evidence_type": "telemetry_event",
                "source_ref": ev.event_id,
                "title": f"{ev.source_id} -> {ev.destination_id} ({ev.protocol_label})",
                "description": f"Normalized telemetry event ({ev.event_category}, {ev.direction}) via {ev.provider_id}.",
                "timestamp": ev.event_timestamp,
                "provenance": ev.provenance,
                "is_synthetic": ev.data_origin == "synthetic",
                "integrity_hash": _integrity_hash("telemetry_event", str(tenant_id), ev.event_id, ev.event_timestamp),
                "route": "/defence-readiness",
                "related_refs": [],
                "metadata": {
                    "provider_id": ev.provider_id,
                    "source_id": ev.source_id,
                    "destination_id": ev.destination_id,
                    "protocol_label": ev.protocol_label,
                    "event_category": ev.event_category,
                    "direction": ev.direction,
                    "data_origin": ev.data_origin,
                    "dedup_key": ev.dedup_key,
                },
            }
        )

    # 3. Detection findings (Phase H)
    det_findings, det_total = await list_findings(db, tenant_id=tenant_id, limit=max_per_table, offset=0)
    for fnd in det_findings[:max_per_table]:
        fid = fnd["finding_id"]
        deid = _eid("detection_finding", fid)
        add_item(
            {
                "evidence_id": deid,
                "evidence_type": "detection_finding",
                "source_ref": fid,
                "title": fnd["title"],
                "description": fnd["explanation"],
                "timestamp": fnd.get("detected_at") or _iso(None),
                "provenance": f"rule:{fnd['rule_id']}:{fnd['rule_version']}",
                "is_synthetic": fnd.get("data_origin") == "synthetic",
                "integrity_hash": _integrity_hash("detection_finding", str(tenant_id), fid, fnd.get("rule_version", "")),
                "route": "/defence-readiness",
                "related_refs": [],
                "metadata": {
                    "rule_id": fnd["rule_id"],
                    "rule_version": fnd["rule_version"],
                    "severity": fnd["severity"],
                    "confidence": fnd["confidence"],
                    "status": fnd["status"],
                    "data_origin": fnd.get("data_origin", "synthetic"),
                    "correlation_id": fnd.get("correlation_id"),
                    "supporting_event_ids": fnd.get("supporting_event_ids", []),
                },
            }
        )
        # Link detection finding to its supporting telemetry events
        for ev_id in (fnd.get("supporting_event_ids") or [])[:20]:
            tel_eid = _eid("telemetry_event", str(ev_id))
            if tel_eid in by_id:
                link(deid, tel_eid, "supported_by_event", "supported by")

    # 4. Agent tasks
    tasks = (
        await db.execute(
            select(TaskSessionRow)
            .where(TaskSessionRow.tenant_id == tenant_id)
            .order_by(TaskSessionRow.updated_at.desc())
            .limit(max_per_table)
        )
    ).scalars().all()
    for t in tasks:
        tid = _eid("agent_task", str(t.id))
        cp = dict(t.checkpoint or {})
        is_syn = bool(cp.get("is_synthetic", False))
        add_item(
            {
                "evidence_id": tid,
                "evidence_type": "agent_task",
                "source_ref": str(t.id),
                "title": t.title,
                "description": (t.summary or f"Task status: {t.status}")[:400],
                "timestamp": _iso(t.updated_at or t.created_at),
                "provenance": f"task:{t.status}",
                "is_synthetic": is_syn,
                "integrity_hash": _integrity_hash("agent_task", str(tenant_id), str(t.id), t.status),
                "route": f"/tasks/{t.id}",
                "related_refs": [],
                "metadata": {"status": t.status, "progress": t.progress, "session_id": str(t.agent_session_id)},
            }
        )
        cls_ref = (cp.get("classification") or {}).get("classification_id")
        if cls_ref and _eid("classification", cls_ref) in by_id:
            link(tid, _eid("classification", cls_ref), "analyzes_classification", "analyzes")
        cor_ref = (cp.get("correlation") or {}).get("correlation_id")
        if cor_ref and _eid("correlation", cor_ref) in by_id:
            link(tid, _eid("correlation", cor_ref), "analyzes_correlation", "analyzes")
        for ev_id in (cp.get("supporting_event_ids") or [])[:20]:
            ev_eid = _eid("synthetic_event", str(ev_id))
            if ev_eid in by_id:
                link(tid, ev_eid, "references_event", "references")

    # 5. Immutable execution events
    exec_events = (
        await db.execute(
            select(ExecutionEventRow)
            .where(ExecutionEventRow.tenant_id == tenant_id)
            .order_by(ExecutionEventRow.created_at.desc())
            .limit(max_per_table)
        )
    ).scalars().all()
    for ev in exec_events:
        evid = _eid("execution_event", str(ev.id))
        payload = dict(ev.payload or {})
        add_item(
            {
                "evidence_id": evid,
                "evidence_type": "execution_event",
                "source_ref": str(ev.id),
                "title": ev.action,
                "description": ev.message[:400],
                "timestamp": _iso(ev.created_at),
                "provenance": f"actor:{ev.actor}",
                "is_synthetic": bool(payload.get("is_synthetic", False)),
                "integrity_hash": _integrity_hash("execution_event", str(tenant_id), str(ev.id), ev.action),
                "route": f"/tasks/{ev.task_id}" if ev.task_id else "/activity",
                "related_refs": [],
                "metadata": {"level": ev.level, "actor": ev.actor, "action": ev.action},
            }
        )
        if ev.task_id and _eid("agent_task", str(ev.task_id)) in by_id:
            link(_eid("agent_task", str(ev.task_id)), evid, "emitted_event", "emitted")

    # 6. Persistent memory records
    memories = (
        await db.execute(
            select(MemoryRecordRow)
            .where(MemoryRecordRow.tenant_id == tenant_id)
            .order_by(MemoryRecordRow.updated_at.desc())
            .limit(max_per_table)
        )
    ).scalars().all()
    for mem in memories:
        mid = _eid("memory_record", str(mem.id))
        tags = list(mem.tags or [])
        add_item(
            {
                "evidence_id": mid,
                "evidence_type": "memory_record",
                "source_ref": str(mem.id),
                "title": mem.title,
                "description": (mem.content or "")[:400],
                "timestamp": _iso(mem.updated_at or mem.created_at),
                "provenance": f"memory:{mem.memory_type}",
                "is_synthetic": "synthetic" in {str(t).lower() for t in tags},
                "integrity_hash": _integrity_hash("memory_record", str(tenant_id), str(mem.id), mem.title),
                "route": "/memory",
                "related_refs": [],
                "metadata": {"memory_type": mem.memory_type, "tags": tags, "confidence": mem.confidence},
            }
        )
        if mem.source_session_id:
            for t in tasks:
                if t.agent_session_id == mem.source_session_id:
                    link(_eid("agent_task", str(t.id)), mid, "saved_memory", "saved memory")
                    break

    # 7. Human interactions
    interactions = (
        await db.execute(
            select(HumanInteractionRow)
            .where(HumanInteractionRow.tenant_id == tenant_id)
            .order_by(HumanInteractionRow.created_at.desc())
            .limit(max_per_table)
        )
    ).scalars().all()
    for hi in interactions:
        hid = _eid("human_interaction", str(hi.id))
        add_item(
            {
                "evidence_id": hid,
                "evidence_type": "human_interaction",
                "source_ref": str(hi.id),
                "title": f"{hi.interaction_type}: {hi.status}",
                "description": hi.question[:400],
                "timestamp": _iso(hi.responded_at or hi.created_at),
                "provenance": f"human:{hi.responded_by or 'pending'}",
                "is_synthetic": False,
                "integrity_hash": _integrity_hash("human_interaction", str(tenant_id), str(hi.id), hi.status),
                "route": f"/tasks/{hi.task_id}",
                "related_refs": [],
                "metadata": {"interaction_type": hi.interaction_type, "status": hi.status},
            }
        )
        if _eid("agent_task", str(hi.task_id)) in by_id:
            link(_eid("agent_task", str(hi.task_id)), hid, "requested_interaction", "requested")

    items.sort(key=lambda x: (x["timestamp"], x["evidence_id"]), reverse=True)
    return items


async def get_evidence_overview(db: AsyncSession, *, tenant_id: UUID) -> dict[str, Any]:
    items = await build_evidence_index(db, tenant_id=tenant_id)
    by_type = dict(Counter(i["evidence_type"] for i in items))
    cls_dist = dict(
        Counter(i["metadata"].get("label") for i in items if i["evidence_type"] == "classification" and i["metadata"].get("label"))
    )
    related_tasks = sum(1 for i in items if i["evidence_type"] == "agent_task")
    synthetic_count = sum(1 for i in items if i["is_synthetic"])
    return {
        "total_evidence": len(items),
        "by_category": by_type,
        "related_tasks": related_tasks,
        "synthetic_count": synthetic_count,
        "classification_distribution": cls_dist,
        "recent_activity": items[:10],
    }


async def search_evidence(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    q: str = "",
    evidence_type: str | None = None,
    is_synthetic: bool | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    sort_dir: str = "desc",
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    items = await build_evidence_index(db, tenant_id=tenant_id)
    q_l = q.strip().lower()
    filtered = []
    for item in items:
        if evidence_type and item["evidence_type"] != evidence_type:
            continue
        if is_synthetic is not None and bool(item["is_synthetic"]) != is_synthetic:
            continue
        if start_time and item["timestamp"] < start_time:
            continue
        if end_time and item["timestamp"] > end_time:
            continue
        if q_l:
            blob = f"{item['evidence_id']} {item['title']} {item['description']} {item['provenance']}".lower()
            if q_l not in blob:
                continue
        filtered.append(item)
    filtered.sort(key=lambda x: (x["timestamp"], x["evidence_id"]), reverse=(sort_dir != "asc"))
    return filtered[offset : offset + limit], len(filtered)


async def get_evidence_detail(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    evidence_id: str,
) -> dict[str, Any] | None:
    items = await build_evidence_index(db, tenant_id=tenant_id)
    by_id = {i["evidence_id"]: i for i in items}
    target = by_id.get(evidence_id)
    if target is None:
        return None
    related_ids = {r["evidence_id"] for r in target["related_refs"]}
    # Include reverse references pointing at target
    for other in items:
        if any(r["evidence_id"] == evidence_id for r in other["related_refs"]):
            related_ids.add(other["evidence_id"])
    related = [by_id[rid] for rid in sorted(related_ids) if rid in by_id and rid != evidence_id]
    return {"item": target, "related_items": related}


async def get_evidence_graph(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    focus_id: str | None = None,
    limit: int = 80,
) -> dict[str, Any]:
    items = await build_evidence_index(db, tenant_id=tenant_id)
    by_id = {i["evidence_id"]: i for i in items}

    if focus_id and focus_id in by_id:
        keep = {focus_id}
        for r in by_id[focus_id]["related_refs"]:
            keep.add(r["evidence_id"])
        for other in items:
            if any(r["evidence_id"] == focus_id for r in other["related_refs"]):
                keep.add(other["evidence_id"])
        selected = [by_id[k] for k in sorted(keep) if k in by_id]
    else:
        selected = items[:limit]

    selected_ids = {i["evidence_id"] for i in selected}
    nodes = [
        {
            "id": i["evidence_id"],
            "type": i["evidence_type"],
            "label": i["title"][:64],
            "is_synthetic": i["is_synthetic"],
            "timestamp": i["timestamp"],
            "provenance": i["provenance"],
            "route": i["route"],
        }
        for i in selected
    ]
    edges = []
    seen_edges: set[tuple[str, str, str]] = set()
    for i in selected:
        for r in i["related_refs"]:
            dst = r["evidence_id"]
            if dst in selected_ids:
                key = (i["evidence_id"], dst, r["relation"])
                if key not in seen_edges:
                    seen_edges.add(key)
                    edges.append(
                        {
                            "source": i["evidence_id"],
                            "target": dst,
                            "relation": r["relation"],
                            "label": r["label"],
                        }
                    )
    return {
        "graph_scope": "unified_evidence",
        "focus_id": focus_id,
        "nodes": nodes,
        "edges": edges,
    }
