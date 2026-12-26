"""Analyst UX, lifecycle governance, copilot, memory, and orchestration workflows.

Extracted from `v06_decision_quality.py` (Layers E–F modularization) and backed by
`InvestigationRepository` (4 dedicated normalized tables + read-only legacy
`GraphNodeRow` fallback).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.runtime.investigation_repository import InvestigationRepository
from backend_api.shared.execution_event_repository import ExecutionEventRepository

ALLOWED_REVIEW_STATUSES = {"needs_review", "verified_offline", "false_positive", "escalated"}

LIFECYCLE_STATES = ("open", "investigating", "reviewed", "closed")
ALLOWED_LIFECYCLE_TRANSITIONS: dict[str, set[str]] = {
    "open": {"investigating", "reviewed"},
    "investigating": {"reviewed", "open"},
    "reviewed": {"investigating", "closed"},
    "closed": {"investigating"},  # explicit reopen without overwriting history
}
ALLOWED_REVIEW_OUTCOMES = {"confirmed", "disputed", "inconclusive", "false_positive"}

ALLOWED_COPILOT_DECISIONS = {"accepted", "rejected", "challenged"}


def _utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_investigation_copilot(report: dict[str, Any]) -> dict[str, Any]:
    """Deterministically synthesize a grounded analyst copilot view from a V0.6/V0.7 report.

    Strictly offline & non-operational: never executes actions, never promotes hypotheses to facts.
    """
    ev_intel = dict(report.get("evidence_intelligence") or {})
    consensus = dict(report.get("consensus") or {})
    risk = dict(report.get("risk_intelligence") or {})
    challenge = dict(report.get("independent_challenge") or {})
    disagreements = list(report.get("agent_disagreements") or [])
    agents = dict(report.get("agent_contributions") or {})
    completed = sum(1 for a in agents.values() if isinstance(a, dict) and a.get("status") == "completed")
    failed = sum(1 for a in agents.values() if isinstance(a, dict) and a.get("status") == "failed")
    outcome = str(consensus.get("outcome") or "insufficient_evidence")
    severity = str(risk.get("severity") or "low")
    confidence = risk.get("confidence", 0.0)

    narrative = (
        f"Across {ev_intel.get('total_events', 0)} normalized offline event(s) from "
        f"{ev_intel.get('independent_source_count', 0)} provenance source(s), "
        f"{completed} specialist agent(s) completed ({failed} failed). "
        f"Evidence-weighted consensus is '{outcome}' with severity='{severity}' and "
        f"heuristic confidence={confidence}. QA challenge status is "
        f"'{challenge.get('challenge_status') or 'unknown'}'. Simulation-only; zero live enforcement."
    )

    why_conclusions: list[str] = list(consensus.get("reasons") or [])
    if failed:
        why_conclusions.append(f"{failed} specialist agent(s) failed and were isolated from the remaining {completed}.")
    if disagreements:
        why_conclusions.append(f"{len(disagreements)} cross-agent disagreement(s) prevented uncontested consensus.")
    if not why_conclusions:
        why_conclusions.append("Conclusions derive strictly from deterministic offline rule evaluations.")

    unresolved_questions: list[str] = []
    for item in ev_intel.get("missing_evidence") or []:
        unresolved_questions.append(f"Missing context: {item}.")
    if ev_intel.get("malformed_timestamp_event_ids"):
        unresolved_questions.append(
            f"What is the true chronological order for {len(ev_intel['malformed_timestamp_event_ids'])} event(s) with malformed timestamps?"
        )
    if challenge.get("challenge_status") == "rejected":
        unresolved_questions.append("Which independent source records can corroborate or refute the QA-rejected claim(s)?")
    if not unresolved_questions:
        unresolved_questions.append("Are additional independent telemetry sources available to verify synthetic observations?")

    separated_hypotheses = [
        {"hypothesis": str(h), "is_fact": False, "requires_corroboration": True}
        for h in (report.get("hypotheses") or [])
    ]

    steps: list[dict[str, Any]] = [
        {
            "step_id": "rec-verify-evidence",
            "action": "Verify supporting and contradicting evidence references in Evidence Explorer.",
            "rationale": "Ensures every analyst conclusion traces back to raw normalized records.",
            "operational": False,
        },
        {
            "step_id": "rec-corroborate-sources",
            "action": "Gather a second independent sanitized log source if only one provenance source exists.",
            "rationale": "Single-source observations cannot establish independent corroboration.",
            "operational": False,
        },
    ]
    if challenge.get("challenge_status") == "rejected" or disagreements:
        steps.append({
            "step_id": "rec-resolve-dispute",
            "action": "Manually inspect QA-rejected claims and cross-agent disagreements before closing.",
            "rationale": "Prevents disputed or unsupported assumptions from entering closure records.",
            "operational": False,
        })
    if ev_intel.get("malformed_timestamp_event_ids"):
        steps.append({
            "step_id": "rec-fix-upstream-timestamps",
            "action": "Inspect upstream export format for events with invalid timestamps (do not silently alter raw records).",
            "rationale": "Preserves forensic integrity while addressing chronological uncertainty.",
            "operational": False,
        })

    return {
        "report_id": report.get("report_id"),
        "investigation_id": report.get("investigation_id"),
        "mode": "deterministic_offline_copilot",
        "narrative": narrative,
        "why_conclusions": why_conclusions,
        "unresolved_questions": unresolved_questions,
        "separated_hypotheses": separated_hypotheses,
        "recommended_investigative_steps": steps,
        "executive_brief": (
            f"Offline outcome: {outcome.upper()} | Severity: {severity.upper()} | "
            f"Confidence: {confidence} | Agents: {completed}/{len(agents)} completed | "
            "No live enforcement executed."
        ),
        "technical_summary": (
            f"fp={report.get('content_fingerprint') or 'n/a'} | "
            f"events={ev_intel.get('total_events', 0)} | "
            f"obs_edges={ev_intel.get('observed_relation_count', 0)} | "
            f"inf_edges={ev_intel.get('inferred_relation_count', 0)} | "
            f"qa={challenge.get('challenge_status') or 'unknown'} | "
            f"duplicates={ev_intel.get('duplicate_event_ids', 0)}"
        ),
        "is_simulated": True,
        "enforcement_enabled": False,
        "enforcement_executed": False,
    }


async def record_analyst_note(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    report_id: str,
    actor: str,
    note: str,
    review_status: str = "needs_review",
) -> dict[str, Any]:
    """Persist a tenant-scoped analyst review note attached to an existing V0.6 report."""
    repo = InvestigationRepository()
    report = await repo.get_report(db, tenant_id=tenant_id, report_id=report_id)
    if report is None:
        raise LookupError(f"Report '{report_id}' not found for this tenant.")
    clean_note = str(note or "").strip()
    if not clean_note:
        raise ValueError("Analyst note text must not be empty.")
    if len(clean_note) > 2000:
        raise ValueError("Analyst note must be 2000 characters or fewer.")
    status_val = str(review_status or "needs_review").strip().lower()
    if status_val not in ALLOWED_REVIEW_STATUSES:
        raise ValueError(f"Invalid review_status '{status_val}'. Allowed: {sorted(ALLOWED_REVIEW_STATUSES)}.")

    note_id = f"note-{uuid4().hex[:12]}"
    payload: dict[str, Any] = {
        "note_id": note_id,
        "report_id": report_id,
        "investigation_id": report.get("investigation_id"),
        "actor": actor,
        "note": clean_note,
        "review_status": status_val,
        "created_at": _utc_iso(),
        "is_simulated": True,
        "enforcement_executed": False,
    }
    await repo.save_analyst_note(db, tenant_id=tenant_id, note_payload=payload)
    await ExecutionEventRepository().append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="v12_analyst_note.recorded",
        message=f"Recorded analyst note {note_id} on {report_id} (status={status_val})",
        payload={"note_id": note_id, "report_id": report_id, "review_status": status_val, "enforcement_executed": False},
    )
    await db.commit()
    return payload


async def list_analyst_notes(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    report_id: str,
    limit: int = 50,
) -> list[dict[str, Any]]:
    repo = InvestigationRepository()
    report = await repo.get_report(db, tenant_id=tenant_id, report_id=report_id)
    if report is None:
        raise LookupError(f"Report '{report_id}' not found for this tenant.")
    return await repo.list_analyst_notes(db, tenant_id=tenant_id, report_id=report_id, limit=limit)


def _format_lifecycle_state(
    *,
    report_id: str,
    investigation_id: Any,
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    latest = history[-1] if history else None
    cur_state = latest["to_state"] if latest else "open"
    return {
        "report_id": report_id,
        "investigation_id": investigation_id,
        "current_state": cur_state,
        "current_outcome": latest.get("review_outcome") if latest else None,
        "current_owner": latest.get("owner") if latest else None,
        "allowed_next_states": sorted(ALLOWED_LIFECYCLE_TRANSITIONS[cur_state]),
        "revision_count": len(history),
        "history": history,
        "is_simulated": True,
        "enforcement_executed": False,
    }


async def get_lifecycle_state(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    report_id: str,
) -> dict[str, Any]:
    """Return current investigation lifecycle state and append-only revision history."""
    repo = InvestigationRepository()
    report = await repo.get_report(db, tenant_id=tenant_id, report_id=report_id)
    if report is None:
        raise LookupError(f"Report '{report_id}' not found for this tenant.")

    history = await repo.list_lifecycle_events(db, tenant_id=tenant_id, report_id=report_id)
    return _format_lifecycle_state(
        report_id=report_id,
        investigation_id=report.get("investigation_id"),
        history=history,
    )


async def record_lifecycle_transition(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    report_id: str,
    actor: str,
    to_state: str,
    reason: str,
    review_outcome: str | None = None,
    owner: str | None = None,
    evidence_refs: list[str] | None = None,
    closure_summary: str | None = None,
) -> dict[str, Any]:
    """Append an immutable lifecycle decision record (never overwrites prior history)."""
    cur = await get_lifecycle_state(db, tenant_id=tenant_id, report_id=report_id)
    from_state = cur["current_state"]
    target = str(to_state or "").strip().lower()
    if target not in ALLOWED_LIFECYCLE_TRANSITIONS.get(from_state, set()):
        raise ValueError(
            f"Invalid transition '{from_state}' -> '{target}'. "
            f"Allowed: {sorted(ALLOWED_LIFECYCLE_TRANSITIONS.get(from_state, set()))}."
        )
    clean_reason = str(reason or "").strip()
    if not clean_reason:
        raise ValueError("Decision reason is required for lifecycle transitions.")

    outcome_val = str(review_outcome).strip().lower() if review_outcome else None
    if outcome_val and outcome_val not in ALLOWED_REVIEW_OUTCOMES:
        raise ValueError(f"Invalid review_outcome '{outcome_val}'. Allowed: {sorted(ALLOWED_REVIEW_OUTCOMES)}.")
    if target in {"reviewed", "closed"} and not (outcome_val or cur.get("current_outcome")):
        raise ValueError(f"review_outcome is required when transitioning to '{target}'.")
    final_outcome = outcome_val or cur.get("current_outcome")

    clean_closure = str(closure_summary or "").strip()
    if target == "closed" and not clean_closure:
        raise ValueError("closure_summary is required when closing an investigation.")

    refs = [str(r).strip() for r in (evidence_refs or []) if str(r).strip()]
    seq = int(cur["revision_count"]) + 1
    decision_id = f"dec-{uuid4().hex[:12]}"
    record: dict[str, Any] = {
        "decision_id": decision_id,
        "seq": seq,
        "report_id": report_id,
        "investigation_id": cur["investigation_id"],
        "from_state": from_state,
        "to_state": target,
        "review_outcome": final_outcome,
        "owner": str(owner).strip() if owner else cur.get("current_owner"),
        "actor": actor,
        "reason": clean_reason,
        "evidence_refs": refs,
        "closure_summary": clean_closure or None,
        "is_reopen": from_state == "closed" and target == "investigating",
        "created_at": _utc_iso(),
        "is_simulated": True,
        "enforcement_executed": False,
    }
    repo = InvestigationRepository()
    await repo.append_lifecycle_event(db, tenant_id=tenant_id, record=record)
    await ExecutionEventRepository().append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="v13_lifecycle.transition",
        message=f"Lifecycle transition #{seq} on {report_id}: {from_state} -> {target} (outcome={final_outcome})",
        payload={"decision_id": decision_id, "report_id": report_id, "from_state": from_state, "to_state": target, "enforcement_executed": False},
    )
    await db.commit()
    return await get_lifecycle_state(db, tenant_id=tenant_id, report_id=report_id)


async def list_copilot_decisions(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    report_id: str,
) -> list[dict[str, Any]]:
    repo = InvestigationRepository()
    report = await repo.get_report(db, tenant_id=tenant_id, report_id=report_id)
    if report is None:
        raise LookupError(f"Report '{report_id}' not found for this tenant.")
    return await repo.list_copilot_decisions(db, tenant_id=tenant_id, report_id=report_id)


async def record_copilot_decision(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    report_id: str,
    actor: str,
    step_id: str,
    decision: str,
    rationale: str = "",
) -> dict[str, Any]:
    """Persist an analyst accept/reject/challenge decision on a copilot recommendation."""
    repo = InvestigationRepository()
    report = await repo.get_report(db, tenant_id=tenant_id, report_id=report_id)
    if report is None:
        raise LookupError(f"Report '{report_id}' not found for this tenant.")
    clean_step = str(step_id or "").strip()
    if not clean_step:
        raise ValueError("step_id is required.")
    dec_val = str(decision or "").strip().lower()
    if dec_val not in ALLOWED_COPILOT_DECISIONS:
        raise ValueError(f"Invalid decision '{dec_val}'. Allowed: {sorted(ALLOWED_COPILOT_DECISIONS)}.")

    dec_id = f"cpd-{uuid4().hex[:12]}"
    payload: dict[str, Any] = {
        "decision_id": dec_id,
        "report_id": report_id,
        "step_id": clean_step,
        "decision": dec_val,
        "rationale": str(rationale or "").strip(),
        "actor": actor,
        "created_at": _utc_iso(),
        "is_simulated": True,
        "enforcement_executed": False,
    }
    await repo.save_copilot_decision(db, tenant_id=tenant_id, decision_payload=payload)
    await ExecutionEventRepository().append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="v14_copilot.decision_recorded",
        message=f"Analyst {dec_val} copilot step '{clean_step}' on {report_id}",
        payload={"decision_id": dec_id, "report_id": report_id, "step_id": clean_step, "decision": dec_val, "enforcement_executed": False},
    )
    await db.commit()
    return payload


async def build_intelligence_memory_matches(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    report_id: str,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Return prior tenant-scoped reports matching provenance/outcome (never treated as current fact)."""
    repo = InvestigationRepository()
    current = await repo.get_report(db, tenant_id=tenant_id, report_id=report_id)
    if current is None:
        raise LookupError(f"Report '{report_id}' not found for this tenant.")
    cur_sources = set((current.get("evidence_intelligence") or {}).get("sources") or [])
    cur_sev = (current.get("risk_intelligence") or {}).get("severity")

    prior = await repo.list_reports(db, tenant_id=tenant_id, limit=50)
    matches: list[dict[str, Any]] = []
    for r in prior:
        rid = r.get("report_id")
        if rid == report_id:
            continue
        r_sources = set((r.get("evidence_intelligence") or {}).get("sources") or [])
        shared_sources = sorted(cur_sources & r_sources)
        same_sev = (r.get("risk_intelligence") or {}).get("severity") == cur_sev
        if not shared_sources and not same_sev:
            continue
        matches.append({
            "report_id": rid,
            "investigation_id": r.get("investigation_id"),
            "shared_sources": shared_sources,
            "same_severity": same_sev,
            "historical_outcome": (r.get("consensus") or {}).get("outcome"),
            "historical_severity": (r.get("risk_intelligence") or {}).get("severity"),
            "created_at": r.get("created_at"),
            "historical_only": True,
            "is_current_fact": False,
        })
        if len(matches) >= max(1, min(limit, 20)):
            break
    return matches


async def get_orchestration_overview(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    limit: int = 20,
) -> dict[str, Any]:
    """Return unified, prioritized tenant investigation queue with explainable ranking."""
    repo = InvestigationRepository()
    reports = await repo.list_reports(db, tenant_id=tenant_id, limit=max(1, min(limit, 50)))
    report_ids = [str(r.get("report_id") or "") for r in reports if r.get("report_id")]
    lifecycle_by_report = await repo.batch_list_lifecycle_events(
        db,
        tenant_id=tenant_id,
        report_ids=report_ids,
    )

    sev_weight = {"critical": 60, "high": 45, "medium": 25, "low": 10}
    state_dist: dict[str, int] = {"open": 0, "investigating": 0, "reviewed": 0, "closed": 0}
    queue: list[dict[str, Any]] = []

    for r in reports:
        rid = str(r.get("report_id") or "")
        lc = _format_lifecycle_state(
            report_id=rid,
            investigation_id=r.get("investigation_id"),
            history=lifecycle_by_report.get(rid, []),
        )
        st = str(lc.get("current_state") or "open")
        state_dist[st] = state_dist.get(st, 0) + 1

        sev = str((r.get("risk_intelligence") or {}).get("severity") or "low")
        outcome = str((r.get("consensus") or {}).get("outcome") or "insufficient_evidence")
        score = sev_weight.get(sev, 10)
        reasons = [f"Severity '{sev}' (+{sev_weight.get(sev, 10)})."]

        if outcome == "disputed":
            score += 20
            reasons.append("Disputed consensus / QA disagreement (+20).")
        if any(d.get("type") == "partial_agent_failure" for d in (r.get("agent_disagreements") or [])):
            score += 10
            reasons.append("Partial specialist agent failure (+10).")
        if st in {"open", "investigating"}:
            score += 10
            reasons.append(f"Active lifecycle state '{st}' (+10).")
        elif st == "closed":
            score = max(0, score - 20)
            reasons.append("Closed investigation (-20).")

        tier = "p1" if score >= 80 else ("p2" if score >= 55 else ("p3" if score >= 30 else "p4"))
        queue.append({
            "report_id": rid,
            "investigation_id": r.get("investigation_id"),
            "severity": sev,
            "confidence": (r.get("risk_intelligence") or {}).get("confidence", 0.0),
            "outcome": outcome,
            "lifecycle_state": st,
            "owner": lc.get("current_owner"),
            "priority_score": score,
            "priority_tier": tier,
            "priority_reasons": reasons,
            "agent_count": r.get("agent_count", 0),
        })

    queue.sort(key=lambda item: (-item["priority_score"], item["report_id"]))
    return {
        "total_investigations": len(queue),
        "lifecycle_distribution": state_dist,
        "prioritized_queue": queue,
        "is_simulated": True,
        "enforcement_enabled": False,
        "enforcement_executed": False,
    }
