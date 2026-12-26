"""PhantomNet V0.6 — Unified AI Defence Intelligence & Decision Quality Engine.

Slimmed orchestrator and backward-compatible facade delegating to:
  - `decision_consensus.py`: evidence intelligence, disagreement tracking,
    independent challenge, evidence-weighted consensus, and risk explainability.
  - `analyst_workflow.py`: deterministic copilot, analyst notes, append-only
    lifecycle governance, intelligence memory, and orchestration overview.
  - `investigation_repository.py`: 4 dedicated normalized tables with legacy
    `GraphNodeRow` read-only fallback.

Safety invariants:
  - `enforcement_enabled=False`, `enforcement_executed=False`,
    `is_simulated=True`, `can_self_approve=False`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.runtime.analyst_workflow import (
    ALLOWED_COPILOT_DECISIONS,
    ALLOWED_LIFECYCLE_TRANSITIONS,
    ALLOWED_REVIEW_OUTCOMES,
    ALLOWED_REVIEW_STATUSES,
    LIFECYCLE_STATES,
    build_intelligence_memory_matches,
    build_investigation_copilot,
    get_lifecycle_state,
    get_orchestration_overview,
    list_analyst_notes,
    list_copilot_decisions,
    record_analyst_note,
    record_copilot_decision,
    record_lifecycle_transition,
)
from backend_api.runtime.decision_consensus import (
    _audit_evidence_references,
    _build_claim_traceability,
    _build_correlation_explanations,
    _build_evidence_completeness,
    _compute_content_fingerprint,
    analyze_agent_disagreements,
    build_evidence_intelligence,
    build_explainable_risk_intelligence,
    compute_evidence_weighted_consensus,
    run_independent_challenge,
)
from backend_api.runtime.investigation_repository import (
    INVESTIGATION_METADATA,
    InvestigationRepository,
    V06_REPORT_SCOPE,
    V12_ANALYST_NOTE_SCOPE,
    V13_LIFECYCLE_SCOPE,
    V14_COPILOT_DECISION_SCOPE,
)
from backend_api.runtime.v05_investigation_engine import run_v05_investigation
from backend_api.shared.execution_event_repository import ExecutionEventRepository
from backend_api.traffic_intel.models import NormalizedTrafficEvent

V06_ENGINE_VERSION = "0.6.0"


def _utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


async def run_v06_decision_quality(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    events: list[NormalizedTrafficEvent],
    actor: str = "v06_engine",
    use_llm: bool = False,
    extra_claims: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run the complete V0.6 Unified AI Defence Intelligence & Decision Quality flow."""
    repo = InvestigationRepository()
    await repo.ensure_tables(db)

    v05_report = await run_v05_investigation(
        db,
        tenant_id=tenant_id,
        events=events,
        actor=actor,
        use_llm=use_llm,
        extra_claims=extra_claims,
    )
    events_by_id = {e.event_id: e for e in events}
    report_id = f"rpt-v06-{uuid4().hex[:12]}"
    inv_id = str(v05_report["investigation_id"])

    evidence_intel = build_evidence_intelligence(
        events,
        v05_report["evidence_graph"],
        v05_report["qa"],
        timestamp_warnings=list((v05_report.get("attack_chain_reconstruction") or {}).get("timestamp_warnings") or []),
    )
    disagreements = analyze_agent_disagreements(v05_report)
    challenge = run_independent_challenge(
        events_by_id=events_by_id,
        v05_report=v05_report,
        disagreements=disagreements,
    )
    consensus = compute_evidence_weighted_consensus(
        evidence_intel=evidence_intel,
        disagreements=disagreements,
        challenge=challenge,
        v05_report=v05_report,
    )
    risk_intel = build_explainable_risk_intelligence(
        v05_report=v05_report,
        evidence_intel=evidence_intel,
        consensus=consensus,
    )
    content_fingerprint = _compute_content_fingerprint(
        events=events,
        consensus=consensus,
        risk_intel=risk_intel,
        challenge=challenge,
        disagreements=disagreements,
    )

    cannot_conclude: list[str] = [
        "Cannot claim real-world detection accuracy or operational attack prevention from offline synthetic records.",
        "Cannot authorize or execute live containment, blocking, or endpoint isolation.",
    ]
    if evidence_intel["total_events"] == 0:
        cannot_conclude.append("Cannot assess threat posture with zero source events.")
    if evidence_intel["independent_source_count"] < 2 and evidence_intel["total_events"] > 0:
        cannot_conclude.append("Cannot independently corroborate findings from a single provenance source.")
    if evidence_intel["malformed_timestamp_event_ids"]:
        cannot_conclude.append("Cannot establish strict chronological ordering for events with malformed timestamps.")
    if challenge["challenge_status"] == "rejected":
        cannot_conclude.append("Cannot accept disputed or unsupported claims rejected by independent QA challenge.")
    if any(d["type"] == "partial_agent_failure" for d in disagreements):
        cannot_conclude.append("Cannot guarantee complete cross-domain coverage while one or more specialist agents failed.")

    agent_contributions = {
        ar["agent_id"]: {
            "status": ar["status"],
            "execution_mode": ar.get("execution_mode"),
            "confidence": ar.get("confidence"),
            "evidence_references": ar.get("evidence_references"),
            "limitations": ar.get("limitations"),
            "reasoning_summary": ar.get("reasoning_summary"),
            "duration_ms": ar.get("duration_ms"),
        }
        for ar in (v05_report.get("agent_results") or [])
    }

    unified_context: dict[str, Any] = {
        "investigation_id": inv_id,
        "input_provenance": evidence_intel["sources"],
        "source_evidence": sorted(events_by_id.keys())[:50],
        "agent_findings": agent_contributions,
        "evidence_refs": v05_report["evidence_refs"],
        "confidence": consensus["weighted_confidence"],
        "contradictions": v05_report["contradiction_analysis"]["contradictions"],
        "missing_information": evidence_intel["missing_evidence"],
        "limitations": consensus["confidence_limitations"],
        "history": [
            {"step": "v05_investigation", "report_id": v05_report["report_id"]},
            {"step": "v06_decision_quality", "report_id": report_id},
        ],
        "final_assessment": consensus["outcome"],
    }

    observed_facts = [
        f"{len(events)} normalized offline event(s) from {evidence_intel['independent_source_count']} source(s).",
        f"{evidence_intel['observed_relation_count']} direct observed graph relationship(s).",
    ]
    inferences = [
        f"{evidence_intel['inferred_relation_count']} inferred relationship(s) from correlation/agents.",
        f"Consensus outcome: {consensus['outcome']} (weighted_confidence={consensus['weighted_confidence']}).",
    ]
    hypotheses = [
        s["label"] for s in (v05_report["attack_chain_reconstruction"].get("reconstructed_stages") or [])
    ]
    evidence_completeness = _build_evidence_completeness(
        events=events,
        evidence_intel=evidence_intel,
        ref_audit=challenge.get("agent_ref_audit") or {"valid": True},
    )
    correlation_explanations = _build_correlation_explanations(
        evidence_intel=evidence_intel,
        v05_report=v05_report,
    )
    claim_traceability = _build_claim_traceability(
        v05_report=v05_report,
        consensus=consensus,
    )
    confidence_calibration = {
        "calibrated_on_real_telemetry": False,
        "method": "deterministic_evidence_weighted_heuristic",
        "note": (
            "Confidence scores are deterministic offline heuristic weights (not empirically calibrated "
            "real-world incident probabilities)."
        ),
    }

    result: dict[str, Any] = {
        "engine_version": V06_ENGINE_VERSION,
        "report_id": report_id,
        "content_fingerprint": content_fingerprint,
        "investigation_id": inv_id,
        "v05_report_id": v05_report["report_id"],
        "executive_summary": (
            f"V0.6 offline assessment: outcome={consensus['outcome']}, severity={risk_intel['severity']}, "
            f"weighted_confidence={consensus['weighted_confidence']}, qa={v05_report['qa']['verdict']}. "
            "Simulation-only; zero live enforcement."
        ),
        "shared_investigation_context": unified_context,
        "evidence_intelligence": evidence_intel,
        "evidence_completeness": evidence_completeness,
        "correlation_explanations": correlation_explanations,
        "claim_traceability": claim_traceability,
        "confidence_calibration": confidence_calibration,
        "agent_contributions": agent_contributions,
        "agent_count": len(agent_contributions),
        "agent_disagreements": disagreements,
        "independent_challenge": challenge,
        "consensus": consensus,
        "risk_intelligence": risk_intel,
        "observed_facts": observed_facts,
        "inferences": inferences,
        "hypotheses": hypotheses,
        "cannot_conclude": cannot_conclude,
        "evaluation_limitations": [
            "Synthetic/offline replay scope only; no live telemetry or sensor health verified.",
            "Deterministic rule outputs do not reflect real-LLM reasoning accuracy or cost.",
        ],
        "timeline": v05_report["attack_chain_reconstruction"]["timeline"],
        "evidence_graph": v05_report["evidence_graph"],
        "proposals": v05_report["proposals"],
        "approval": v05_report["approval"],
        "recommended_next_steps": [
            "Review supporting and contradicting evidence references before any human decision.",
            "Resolve any disputed agent findings or missing provenance sources.",
            "Keep enforcement disabled until isolated lab approval is granted.",
        ],
        "created_at": _utc_iso(),
        "is_simulated": True,
        "enforcement_enabled": False,
        "enforcement_executed": False,
        "can_self_approve": False,
    }

    await repo.save_report(db, tenant_id=tenant_id, report=result)
    await ExecutionEventRepository().append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="v06_decision_quality.report_persisted",
        message=f"Persisted V0.6 decision report {report_id} (outcome={consensus['outcome']}, severity={risk_intel['severity']})",
        payload={"report_id": report_id, "investigation_id": inv_id, "outcome": consensus["outcome"], "enforcement_executed": False},
    )
    await db.commit()
    return result


async def list_v06_reports(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    limit: int = 20,
    offset: int = 0,
) -> list[dict[str, Any]]:
    return await InvestigationRepository().list_reports(db, tenant_id=tenant_id, limit=limit, offset=offset)


async def get_v06_report(db: AsyncSession, *, tenant_id: UUID, report_id: str) -> dict[str, Any] | None:
    return await InvestigationRepository().get_report(db, tenant_id=tenant_id, report_id=report_id)


__all__ = [
    "ALLOWED_COPILOT_DECISIONS",
    "ALLOWED_LIFECYCLE_TRANSITIONS",
    "ALLOWED_REVIEW_OUTCOMES",
    "ALLOWED_REVIEW_STATUSES",
    "INVESTIGATION_METADATA",
    "InvestigationRepository",
    "LIFECYCLE_STATES",
    "V06_ENGINE_VERSION",
    "V06_REPORT_SCOPE",
    "V12_ANALYST_NOTE_SCOPE",
    "V13_LIFECYCLE_SCOPE",
    "V14_COPILOT_DECISION_SCOPE",
    "_audit_evidence_references",
    "_build_claim_traceability",
    "_build_correlation_explanations",
    "_build_evidence_completeness",
    "_compute_content_fingerprint",
    "_utc_iso",
    "analyze_agent_disagreements",
    "build_evidence_intelligence",
    "build_explainable_risk_intelligence",
    "build_intelligence_memory_matches",
    "build_investigation_copilot",
    "compute_evidence_weighted_consensus",
    "get_lifecycle_state",
    "get_orchestration_overview",
    "get_v06_report",
    "list_analyst_notes",
    "list_copilot_decisions",
    "list_v06_reports",
    "record_analyst_note",
    "record_copilot_decision",
    "record_lifecycle_transition",
    "run_independent_challenge",
    "run_v06_decision_quality",
]
