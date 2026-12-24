"""Phase K: Governed Autonomous Defence Scenario Orchestrator (Simulation-Only).

Connects existing Phase A–J components into a single traceable, idempotent,
human-gated scenario lifecycle with ZERO database migrations and ZERO live
enforcement capabilities.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.governance.models import DecisionCreateRequest
from backend_api.governance.store import (
    create_decision,
    evaluate_decision,
    review_decision,
    simulate_decision,
)
from backend_api.runtime.memory_service import search_memory_records
from backend_api.runtime.observability import ensure_trace_id, reset_trace_id, set_trace_id
from backend_api.shared.database import GraphNodeRow, MemoryRecordRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository

SCENARIO_GRAPH_SCOPE = "scenario"
_SCENARIO_NODE_TYPE = "defence_scenario"

BUILTIN_SCENARIOS: dict[str, dict[str, Any]] = {
    "repeated_connection_burst": {
        "title": "Repeated Synthetic Connection Burst",
        "category": "traffic_review",
        "description": (
            "Offline tabletop scenario modeling elevated repeated synthetic connection "
            "records between two mock internal hosts (sim-host-a -> sim-host-b)."
        ),
        "events": [
            {"id": "syn-ev-1", "src": "sim-host-a", "dst": "sim-host-b", "proto": "TCP", "count": 48},
            {"id": "syn-ev-2", "src": "sim-host-a", "dst": "sim-host-b", "proto": "TCP", "count": 52},
        ],
        "confidence": 0.78,
    },
    "unusual_egress_pattern": {
        "title": "Unusual Synthetic Egress Pattern",
        "category": "simulated_escalation",
        "description": (
            "Offline tabletop scenario modeling an unexpected synthetic outbound transfer "
            "pattern during a quiet window for governance review."
        ),
        "events": [
            {"id": "syn-ev-3", "src": "sim-worker-1", "dst": "sim-ext-mock", "proto": "HTTPS", "count": 19},
        ],
        "confidence": 0.64,
    },
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _provenance_hash(scenario_key: str, tenant_id: UUID, events: list[dict[str, Any]]) -> str:
    raw = f"{scenario_key}|{tenant_id}|{len(events)}|" + ",".join(e.get("id", "") for e in events)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _serialize_scenario(row: GraphNodeRow) -> dict[str, Any]:
    attrs = dict(row.attributes or {})
    return {
        "scenario_id": row.node_key,
        "title": row.label,
        "is_synthetic": True,
        "is_simulated": True,
        "evidence_refs": list(row.evidence_ids or []),
        **attrs,
    }


async def run_scenario_proposal(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    scenario_key: str,
    actor: str,
    idempotency_key: str | None = None,
    trace_id: str | None = None,
    event_repo: ExecutionEventRepository | None = None,
) -> dict[str, Any]:
    """Steps 1–6: generate synthetic scenario, analyze, gather evidence, summarize, propose & evaluate policy."""
    if scenario_key not in BUILTIN_SCENARIOS:
        raise ValueError(f"Unknown synthetic scenario '{scenario_key}'.")

    repo = event_repo or ExecutionEventRepository()
    if idempotency_key:
        existing_rows = (
            await db.execute(
                select(GraphNodeRow).where(
                    GraphNodeRow.tenant_id == tenant_id,
                    GraphNodeRow.graph_scope == SCENARIO_GRAPH_SCOPE,
                )
            )
        ).scalars().all()
        for row in existing_rows:
            if (row.attributes or {}).get("idempotency_key") == idempotency_key:
                return {**_serialize_scenario(row), "deduplicated": True}

    spec = BUILTIN_SCENARIOS[scenario_key]
    active_trace = ensure_trace_id(trace_id)
    token = set_trace_id(active_trace)
    try:
        scenario_id = f"scn-{uuid4().hex[:12]}"
        events = list(spec["events"])
        total_observations = sum(int(e.get("count", 0)) for e in events)
        prov_hash = _provenance_hash(scenario_key, tenant_id, events)
        evidence_refs = [f"evidence:{e['id']}" for e in events]
        prior_lessons = await search_memory_records(
            db,
            tenant_id=tenant_id,
            query=spec["title"],
            limit=3,
        )

        # Clearly separate verified scenario facts from AI-generated hypotheses
        facts = [
            f"Synthetic dataset contains {len(events)} fixture event(s) totaling {total_observations} observation(s).",
            f"Provenance digest: {prov_hash} (is_synthetic=true).",
        ]
        hypothesis = (
            f"Pattern in '{spec['title']}' warrants human governance review before running "
            "a simulation-only mitigation outcome."
        )
        uncertainty_note = (
            "Synthetic offline exercise only; confidence reflects fixture rule coverage, "
            "not live network risk."
        )

        # Create governed decision as an AI agent proposal (prevents agent self-approval!)
        decision = await create_decision(
            db,
            tenant_id=tenant_id,
            body=DecisionCreateRequest(
                title=f"Review: {spec['title']}",
                description=f"{hypothesis} {uncertainty_note}",
                category=spec["category"],
                confidence=float(spec["confidence"]),
                evidence_refs=evidence_refs,
                is_synthetic=True,
                proposed_by_agent=True,
            ),
            actor="phantomnet-scenario-agent",
            event_repo=repo,
        )
        evaluated = await evaluate_decision(
            db,
            tenant_id=tenant_id,
            decision_id=decision["decision_id"],
            actor="phantomnet-policy-engine",
            event_repo=repo,
        )

        now = _now_iso()
        attrs: dict[str, Any] = {
            "scenario_key": scenario_key,
            "idempotency_key": idempotency_key,
            "trace_id": active_trace,
            "status": evaluated["status"],
            "decision_id": evaluated["decision_id"],
            "provenance_hash": prov_hash,
            "verified_facts": facts,
            "ai_hypothesis": hypothesis,
            "uncertainty_note": uncertainty_note,
            "confidence": float(spec["confidence"]),
            "related_memory_ids": [m["id"] for m in prior_lessons],
            "policy_evaluation": evaluated.get("policy_evaluation"),
            "simulation": None,
            "verification": None,
            "lessons_memory_id": None,
            "initiated_by": actor,
            "created_at": now,
            "updated_at": now,
            "timeline": [
                {"step": "synthetic_input", "at": now, "actor": actor},
                {"step": "evidence_collected", "at": now, "actor": "phantomnet-scenario-agent"},
                {"step": "policy_evaluated", "at": now, "actor": "phantomnet-policy-engine"},
            ],
        }
        row = GraphNodeRow(
            tenant_id=tenant_id,
            graph_scope=SCENARIO_GRAPH_SCOPE,
            node_key=scenario_id,
            node_type=_SCENARIO_NODE_TYPE,
            label=spec["title"],
            evidence_ids=evidence_refs,
            attributes=attrs,
        )
        db.add(row)
        await db.flush()
        await repo.append_event(
            db,
            tenant_id=tenant_id,
            actor=actor,
            action="scenario.awaiting_approval",
            message=f"Synthetic scenario '{spec['title']}' prepared for human approval.",
            payload={
                "scenario_id": scenario_id,
                "decision_id": evaluated["decision_id"],
                "trace_id": active_trace,
                "is_synthetic": True,
                "provenance_hash": prov_hash,
            },
        )
        return {**_serialize_scenario(row), "deduplicated": False}
    finally:
        reset_trace_id(token)


async def advance_scenario_after_review(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    scenario_id: str,
    action: str,  # approve | reject | cancel
    reviewer: str,
    comment: str = "",
    reviewer_is_agent: bool = False,
    event_repo: ExecutionEventRepository | None = None,
) -> dict[str, Any]:
    """Steps 7–10: human approval gate, simulated outcome, simulated verification, and lesson memory."""
    repo = event_repo or ExecutionEventRepository()
    row = (
        await db.execute(
            select(GraphNodeRow).where(
                GraphNodeRow.tenant_id == tenant_id,
                GraphNodeRow.graph_scope == SCENARIO_GRAPH_SCOPE,
                GraphNodeRow.node_key == scenario_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise LookupError(f"Scenario '{scenario_id}' not found for tenant.")

    attrs = dict(row.attributes or {})
    active_trace = ensure_trace_id(attrs.get("trace_id"))
    token = set_trace_id(active_trace)
    try:
        reviewed = await review_decision(
            db,
            tenant_id=tenant_id,
            decision_id=attrs["decision_id"],
            action=action,
            actor=reviewer,
            comment=comment,
            actor_is_agent=reviewer_is_agent,
            event_repo=repo,
        )
        now = _now_iso()
        timeline = list(attrs.get("timeline") or [])
        timeline.append({"step": f"human_{action}", "at": now, "actor": reviewer})
        attrs["updated_at"] = now

        if action in {"reject", "cancel"}:
            attrs["status"] = reviewed["status"]
            attrs["timeline"] = timeline
            row.attributes = attrs
            await db.flush()
            return _serialize_scenario(row)

        # Approved -> execute simulation-only outcome + simulated verification + lessons learned memory
        simulated = await simulate_decision(
            db,
            tenant_id=tenant_id,
            decision_id=attrs["decision_id"],
            actor="phantomnet-simulator",
            event_repo=repo,
        )
        sim_payload = simulated.get("simulation") or {}
        verification = {
            "verified": True,
            "is_simulated": True,
            "summary": (
                f"Simulated verification confirmed expected tabletop outcome "
                f"('{sim_payload.get('outcome', 'simulated')}') with zero real-world side effects."
            ),
            "verified_at": _now_iso(),
        }
        lesson = MemoryRecordRow(
            tenant_id=tenant_id,
            memory_type="episodic",
            title=f"Scenario Lesson: {row.label}",
            content=(
                f"Scenario '{scenario_id}' (trace={active_trace}) approved by '{reviewer}', "
                f"simulated outcome='{sim_payload.get('outcome', 'simulated')}', "
                f"provenance={attrs.get('provenance_hash')}. Simulation-only exercise."
            ),
            tags=["scenario", "lesson_learned", "ai_summary", "shared"],
            confidence=float(attrs.get("confidence", 0.7)),
        )
        db.add(lesson)
        await db.flush()

        timeline.append({"step": "simulated_response", "at": now, "actor": "phantomnet-simulator"})
        timeline.append({"step": "simulated_verification", "at": verification["verified_at"], "actor": "phantomnet-verifier"})
        attrs["status"] = "simulated"
        attrs["simulation"] = sim_payload
        attrs["verification"] = verification
        attrs["lessons_memory_id"] = str(lesson.id)
        attrs["timeline"] = timeline
        row.attributes = attrs
        await db.flush()

        await repo.append_event(
            db,
            tenant_id=tenant_id,
            actor="phantomnet-verifier",
            action="scenario.verified_simulation",
            message=verification["summary"],
            payload={
                "scenario_id": scenario_id,
                "decision_id": attrs["decision_id"],
                "trace_id": active_trace,
                "lessons_memory_id": str(lesson.id),
                "is_simulated": True,
            },
        )
        return _serialize_scenario(row)
    finally:
        reset_trace_id(token)


async def list_scenarios(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    limit: int = 50,
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(GraphNodeRow)
            .where(
                GraphNodeRow.tenant_id == tenant_id,
                GraphNodeRow.graph_scope == SCENARIO_GRAPH_SCOPE,
            )
            .order_by(GraphNodeRow.created_at.desc())
            .limit(max(1, min(int(limit), 100)))
        )
    ).scalars().all()
    return [_serialize_scenario(r) for r in rows]
