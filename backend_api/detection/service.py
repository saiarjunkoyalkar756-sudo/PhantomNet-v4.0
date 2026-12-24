"""Versioned deterministic detection rules & finding persistence (Phase H).

Separates observed rule facts from AI-generated explanations. Every finding
links directly to supporting telemetry event IDs and a rule version.
"""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.shared.database import (
    AgentSessionRow,
    GraphNodeRow,
    MemoryRecordRow,
    TaskSessionRow,
)
from backend_api.shared.execution_event_repository import ExecutionEventRepository
from backend_api.telemetry.models import NormalizedTelemetryEvent
from backend_api.telemetry.service import list_telemetry_events

DETECTION_RULE_VERSION = "det-rules-v1.0"
FINDING_GRAPH_SCOPE = "detection_findings"
_NODE_TYPE = "finding"


def _stable_id(prefix: str, key: str) -> str:
    return f"{prefix}-{hashlib.sha256(key.encode('utf-8')).hexdigest()[:12]}"


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def evaluate_detection_rules(events: list[NormalizedTelemetryEvent]) -> list[dict[str, Any]]:
    """Deterministically evaluate versioned detection rules over normalized telemetry."""
    if not events:
        return []
    now = _now_iso()
    findings: list[dict[str, Any]] = []

    by_source: dict[str, list[NormalizedTelemetryEvent]] = defaultdict(list)
    by_pair: dict[tuple[str, str], list[NormalizedTelemetryEvent]] = defaultdict(list)
    for ev in events:
        by_source[ev.source_id].append(ev)
        by_pair[(ev.source_id, ev.destination_id)].append(ev)

    # Rule 1: Unusual source event frequency (>= 5 events from same source)
    for src, group in sorted(by_source.items()):
        if len(group) >= 5:
            eids = sorted(e.event_id for e in group)
            key = _stable_id("fnd", f"det-freq-burst|{src}|{'|'.join(eids)}")
            findings.append(
                {
                    "finding_id": key,
                    "rule_id": "det-freq-burst",
                    "rule_version": DETECTION_RULE_VERSION,
                    "title": f"High event frequency from {src}",
                    "severity": "medium",
                    "confidence": round(min(0.95, 0.55 + len(group) * 0.04), 2),
                    "explanation": (
                        f"Observed {len(group)} telemetry events from '{src}', exceeding rule threshold (5). "
                        "Observed fact only; requires human or AI-assisted investigation."
                    ),
                    "supporting_event_ids": eids,
                    "data_origin": group[0].data_origin,
                    "correlation_id": _stable_id("cor", f"src|{src}"),
                    "detected_at": now,
                }
            )

    # Rule 2: Repeated source -> destination sequence (>= 4 events)
    for (src, dst), group in sorted(by_pair.items()):
        if len(group) >= 4:
            eids = sorted(e.event_id for e in group)
            key = _stable_id("fnd", f"det-repeated-pair|{src}|{dst}|{'|'.join(eids)}")
            findings.append(
                {
                    "finding_id": key,
                    "rule_id": "det-repeated-pair",
                    "rule_version": DETECTION_RULE_VERSION,
                    "title": f"Repeated connection sequence {src} -> {dst}",
                    "severity": "low",
                    "confidence": 0.72,
                    "explanation": (
                        f"Observed {len(group)} repeated events between '{src}' and '{dst}'. "
                        "Deterministic sequence match, not a confirmed attack."
                    ),
                    "supporting_event_ids": eids,
                    "data_origin": group[0].data_origin,
                    "correlation_id": _stable_id("cor", f"pair|{src}|{dst}"),
                    "detected_at": now,
                }
            )

    # Rule 3: Unexpected protocol deviation relative to dominant protocol
    dominant = Counter(e.protocol_label for e in events).most_common(1)[0][0]
    deviants = [e for e in events if e.protocol_label != dominant]
    if deviants and len(deviants) <= max(2, len(events) // 3):
        eids = sorted(e.event_id for e in deviants)
        protos = sorted({e.protocol_label for e in deviants})
        key = _stable_id("fnd", f"det-proto-deviation|{dominant}|{'|'.join(eids)}")
        findings.append(
            {
                "finding_id": key,
                "rule_id": "det-proto-deviation",
                "rule_version": DETECTION_RULE_VERSION,
                "title": f"Protocol deviation from {dominant}",
                "severity": "low",
                "confidence": 0.65,
                "explanation": (
                    f"Observed protocol label(s) {', '.join(protos)} differing from dominant baseline '{dominant}'."
                ),
                "supporting_event_ids": eids,
                "data_origin": deviants[0].data_origin,
                "correlation_id": _stable_id("cor", f"proto|{dominant}"),
                "detected_at": now,
            }
        )

    return findings


def _serialize_finding(row: GraphNodeRow) -> dict[str, Any]:
    a = dict(row.attributes or {})
    return {
        "finding_id": row.node_key,
        "title": row.label,
        "rule_id": a.get("rule_id"),
        "rule_version": a.get("rule_version", DETECTION_RULE_VERSION),
        "severity": a.get("severity", "low"),
        "confidence": float(a.get("confidence", 0.5)),
        "status": a.get("status", "open"),
        "explanation": a.get("explanation", ""),
        "supporting_event_ids": list(row.evidence_ids or []),
        "data_origin": a.get("data_origin", "synthetic"),
        "correlation_id": a.get("correlation_id"),
        "detected_at": a.get("detected_at"),
        "investigation_task_id": a.get("investigation_task_id"),
    }


async def run_detection_for_tenant(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    actor: str,
    event_repo: ExecutionEventRepository | None = None,
) -> dict[str, Any]:
    """Evaluate rules over tenant telemetry and suppress duplicate findings."""
    repo = event_repo or ExecutionEventRepository()
    events, _ = await list_telemetry_events(db, tenant_id=tenant_id, limit=200, offset=0)
    candidates = evaluate_detection_rules(events)

    existing_rows = (
        await db.execute(
            select(GraphNodeRow).where(
                GraphNodeRow.tenant_id == tenant_id,
                GraphNodeRow.graph_scope == FINDING_GRAPH_SCOPE,
                GraphNodeRow.node_type == _NODE_TYPE,
            )
        )
    ).scalars().all()
    existing_keys = {r.node_key for r in existing_rows}

    created = 0
    suppressed = 0
    for fnd in candidates:
        if fnd["finding_id"] in existing_keys:
            suppressed += 1
            continue
        db.add(
            GraphNodeRow(
                tenant_id=tenant_id,
                graph_scope=FINDING_GRAPH_SCOPE,
                node_key=fnd["finding_id"],
                node_type=_NODE_TYPE,
                label=fnd["title"],
                evidence_ids=fnd["supporting_event_ids"],
                attributes={
                    "rule_id": fnd["rule_id"],
                    "rule_version": fnd["rule_version"],
                    "severity": fnd["severity"],
                    "confidence": fnd["confidence"],
                    "status": "open",
                    "explanation": fnd["explanation"],
                    "data_origin": fnd["data_origin"],
                    "correlation_id": fnd["correlation_id"],
                    "detected_at": fnd["detected_at"],
                    "investigation_task_id": None,
                },
            )
        )
        existing_keys.add(fnd["finding_id"])
        created += 1

    await db.flush()
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="detection.evaluated",
        message=f"Detection rules evaluated: created={created}, suppressed_duplicates={suppressed}.",
        payload={"rule_version": DETECTION_RULE_VERSION, "created": created, "suppressed": suppressed},
    )
    return {
        "rule_version": DETECTION_RULE_VERSION,
        "evaluated_events": len(events),
        "created_findings": created,
        "suppressed_duplicates": suppressed,
    }


async def list_findings(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    severity: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    rows = (
        await db.execute(
            select(GraphNodeRow).where(
                GraphNodeRow.tenant_id == tenant_id,
                GraphNodeRow.graph_scope == FINDING_GRAPH_SCOPE,
                GraphNodeRow.node_type == _NODE_TYPE,
            )
        )
    ).scalars().all()
    items = []
    for row in rows:
        item = _serialize_finding(row)
        if severity and item["severity"] != severity:
            continue
        if status and item["status"] != status:
            continue
        items.append(item)
    items.sort(key=lambda x: (x.get("detected_at") or "", x["finding_id"]), reverse=True)
    return items[offset : offset + limit], len(items)


async def create_finding_investigation_task(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    finding_id: str,
    actor: str,
    event_repo: ExecutionEventRepository | None = None,
) -> dict[str, Any]:
    """Create a real PhantomNet AI investigation task linked to a finding & evidence."""
    repo = event_repo or ExecutionEventRepository()
    row = (
        await db.execute(
            select(GraphNodeRow).where(
                GraphNodeRow.tenant_id == tenant_id,
                GraphNodeRow.graph_scope == FINDING_GRAPH_SCOPE,
                GraphNodeRow.node_type == _NODE_TYPE,
                GraphNodeRow.node_key == finding_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise LookupError("Detection finding not found for tenant.")
    fnd = _serialize_finding(row)

    sess = AgentSessionRow(
        tenant_id=tenant_id,
        title=f"Investigation: {fnd['title']}"[:256],
        agent_key="investigator",
        status="active",
        metadata_json={"finding_id": finding_id, "data_origin": fnd["data_origin"]},
    )
    db.add(sess)
    await db.flush()

    task = TaskSessionRow(
        tenant_id=tenant_id,
        agent_session_id=sess.id,
        title=f"Investigate finding {finding_id}: {fnd['title']}"[:256],
        summary=(
            f"[OBSERVED RULE FACT — {fnd['rule_id']} / {fnd['rule_version']} / origin={fnd['data_origin']}]\n"
            f"{fnd['explanation']}\n"
            f"Supporting events: {', '.join(fnd['supporting_event_ids'][:10])}\n"
            "AI investigation must cite evidence IDs and never invent events or approve decisions."
        ),
        status="created",
        progress=0,
        checkpoint={
            "finding_id": finding_id,
            "data_origin": fnd["data_origin"],
            "observed_facts": fnd["explanation"],
            "supporting_event_ids": fnd["supporting_event_ids"],
            "ai_explanation_status": "pending",
        },
    )
    db.add(task)
    await db.flush()

    attrs = dict(row.attributes or {})
    attrs["status"] = "investigating"
    attrs["investigation_task_id"] = str(task.id)
    row.attributes = attrs

    db.add(
        MemoryRecordRow(
            tenant_id=tenant_id,
            source_session_id=sess.id,
            memory_type="episodic",
            title=f"Finding {finding_id}: {fnd['title']}"[:120],
            content=f"Observed ({fnd['rule_id']}, origin={fnd['data_origin']}): {fnd['explanation']}",
            tags=["detection", "investigation", fnd["data_origin"]],
            confidence=float(fnd["confidence"]),
        )
    )
    await db.flush()
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        task_id=task.id,
        session_id=sess.id,
        actor=actor,
        action="detection.investigation_created",
        message=f"Created AI investigation task for finding '{finding_id}'.",
        payload={"finding_id": finding_id, "data_origin": fnd["data_origin"]},
    )
    return {
        "finding_id": finding_id,
        "task_id": str(task.id),
        "session_id": str(sess.id),
        "status": "investigating",
        "data_origin": fnd["data_origin"],
    }
