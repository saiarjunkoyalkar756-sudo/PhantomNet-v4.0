"""PhantomNet V0.6 — Unified AI Defence Intelligence & Decision Quality Engine.

Builds directly on V0.5 (`run_v05_investigation`) and V0.4.1's 9 existing
specialist agents (`NETWORK_SPECIALIST_AGENTS`) — zero duplicate agents, zero
database migrations, zero live enforcement.

Adds:
  A. Canonical shared investigation context (non-overwriting agent contributions)
  B. Evidence intelligence (duplicates, independence, quality, observed vs inferred)
  C. Multi-agent disagreement tracking
  D. Independent challenge & verification (QA can disagree; rejects fabricated refs)
  E. Evidence-weighted intelligence consensus (never simply averages confidence)
  F. Separated explainable risk intelligence (severity, confidence, evidence strength,
     potential impact, uncertainty, investigation priority)
  G. Unified investigation report distinguishing observed facts, inferences & hypotheses

Safety invariants:
  - `enforcement_enabled=False`, `enforcement_executed=False`, `is_simulated=True`, `can_self_approve=False`
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.runtime.v05_investigation_engine import run_v05_investigation
from backend_api.shared.database import GraphNodeRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository
from backend_api.traffic_intel.models import NormalizedTrafficEvent

V06_ENGINE_VERSION = "0.6.0"
V06_REPORT_SCOPE = "v06_decision_report"
V12_ANALYST_NOTE_SCOPE = "v12_analyst_note"
ALLOWED_REVIEW_STATUSES = {"needs_review", "verified_offline", "false_positive", "escalated"}

V13_LIFECYCLE_SCOPE = "v13_lifecycle_decision"
LIFECYCLE_STATES = ("open", "investigating", "reviewed", "closed")
ALLOWED_LIFECYCLE_TRANSITIONS: dict[str, set[str]] = {
    "open": {"investigating", "reviewed"},
    "investigating": {"reviewed", "open"},
    "reviewed": {"investigating", "closed"},
    "closed": {"investigating"},  # explicit reopen without overwriting history
}
ALLOWED_REVIEW_OUTCOMES = {"confirmed", "disputed", "inconclusive", "false_positive"}

V14_COPILOT_DECISION_SCOPE = "v14_copilot_decision"
ALLOWED_COPILOT_DECISIONS = {"accepted", "rejected", "challenged"}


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


def _build_evidence_completeness(
    *,
    events: list[NormalizedTrafficEvent],
    evidence_intel: dict[str, Any],
    ref_audit: dict[str, Any],
) -> dict[str, Any]:
    """Transparent 0.0..1.0 completeness score broken down by component."""
    total = len(events)
    if total == 0:
        return {
            "score": 0.0,
            "components": {
                "events_present": 0.0,
                "multi_source_corroboration": 0.0,
                "timestamp_validity_ratio": 0.0,
                "duplicate_free_ratio": 0.0,
                "evidence_ref_audit_valid": 1.0 if ref_audit.get("valid") else 0.0,
            },
        }
    bad_ts = len(set(evidence_intel.get("missing_timestamp_event_ids") or []) | set(evidence_intel.get("malformed_timestamp_event_ids") or []))
    ts_ratio = max(0.0, (total - bad_ts) / total)
    dup_ratio = max(0.0, (total - int(evidence_intel.get("duplicate_event_ids") or 0)) / total)
    src_score = 1.0 if int(evidence_intel.get("independent_source_count") or 0) >= 2 else 0.5
    ref_score = 1.0 if ref_audit.get("valid") else 0.0
    score = round((1.0 + src_score + ts_ratio + dup_ratio + ref_score) / 5.0, 3)
    return {
        "score": score,
        "components": {
            "events_present": 1.0,
            "multi_source_corroboration": src_score,
            "timestamp_validity_ratio": round(ts_ratio, 3),
            "duplicate_free_ratio": round(dup_ratio, 3),
            "evidence_ref_audit_valid": ref_score,
        },
    }


def _build_correlation_explanations(
    *,
    evidence_intel: dict[str, Any],
    v05_report: dict[str, Any],
) -> list[str]:
    """Explain in plain language why events were linked (or not linked)."""
    chains = list((v05_report.get("attack_chain_reconstruction") or {}).get("reconstructed_stages") or [])
    out: list[str] = []
    if chains:
        out.append(f"Correlated {len(chains)} stage hypothesis(es) across shared source/target indicators.")
    else:
        out.append("No cross-domain attack-chain stage correlation crossed rule thresholds.")
    if evidence_intel["independent_source_count"] >= 2:
        out.append(f"Events spanned {evidence_intel['independent_source_count']} independent provenance sources ({', '.join(evidence_intel['sources'])}).")
    elif evidence_intel["total_events"] > 0:
        out.append("Single provenance source only; cross-source corroboration unavailable.")
    if evidence_intel["observed_relation_count"] or evidence_intel["inferred_relation_count"]:
        out.append(
            f"Graph contains {evidence_intel['observed_relation_count']} direct observed link(s) "
            f"and {evidence_intel['inferred_relation_count']} inferred correlation link(s)."
        )
    return out


def _build_claim_traceability(
    *,
    v05_report: dict[str, Any],
    consensus: dict[str, Any],
) -> list[dict[str, Any]]:
    """Map key conclusions to supporting event IDs, classification, and QA status."""
    trace: list[dict[str, Any]] = []
    refs = list(v05_report.get("evidence_refs") or [])[:25]
    trace.append({
        "claim": f"Consensus outcome: {consensus['outcome']} (confidence={consensus['weighted_confidence']})",
        "classification": "inferred",
        "qa_status": (v05_report.get("qa") or {}).get("verdict") or "unknown",
        "supporting_event_ids": refs,
    })
    for clm in (v05_report.get("qa") or {}).get("rejected_claims") or []:
        trace.append({
            "claim": str(clm.get("statement") or clm.get("claim_id") or "rejected claim"),
            "classification": "hypothesis",
            "qa_status": "rejected",
            "supporting_event_ids": list(clm.get("supporting_event_ids") or []),
            "qa_reason": str(clm.get("qa_reason") or "rejected"),
        })
    return trace


def _utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _compute_content_fingerprint(
    *,
    events: list[NormalizedTrafficEvent],
    consensus: dict[str, Any],
    risk_intel: dict[str, Any],
    challenge: dict[str, Any],
    disagreements: list[dict[str, Any]],
) -> str:
    """Deterministic SHA-256 over canonical inputs and decision outputs (independent of report_id/created_at)."""
    canonical = {
        "events": sorted(
            [
                {
                    "event_id": e.event_id,
                    "ts": e.timestamp,
                    "src": e.source_id,
                    "dst": e.destination_id,
                    "proto": e.protocol_label,
                    "prov": e.provenance,
                    "meta": e.metadata,
                }
                for e in events
            ],
            key=lambda x: (x["event_id"], str(x["ts"]), str(x["src"])),
        ),
        "consensus_outcome": consensus.get("outcome"),
        "weighted_confidence": consensus.get("weighted_confidence"),
        "severity": risk_intel.get("severity"),
        "risk_score": risk_intel.get("risk_score"),
        "challenge_status": challenge.get("challenge_status"),
        "challenge_types": sorted(c.get("challenge_type", "") for c in challenge.get("challenges", [])),
        "disagreement_types": sorted(d.get("type", "") for d in disagreements),
    }
    return hashlib.sha256(json.dumps(canonical, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:24]


def _audit_evidence_references(
    *,
    events_by_id: dict[str, NormalizedTrafficEvent],
    v05_report: dict[str, Any],
) -> dict[str, Any]:
    """Independently verify that report and agent evidence references resolve to supplied events."""
    unknown_report_refs = sorted(
        {str(eid) for eid in (v05_report.get("evidence_refs") or []) if str(eid) not in events_by_id}
    )
    unknown_agent_refs: dict[str, list[str]] = {}
    for ar in v05_report.get("agent_results") or []:
        bad = sorted({str(eid) for eid in (ar.get("evidence_references") or []) if str(eid) not in events_by_id})
        if bad:
            unknown_agent_refs[str(ar.get("agent_id") or "unknown")] = bad
    return {
        "valid": not unknown_report_refs and not unknown_agent_refs,
        "unknown_report_refs": unknown_report_refs,
        "unknown_agent_refs": unknown_agent_refs,
    }


def build_evidence_intelligence(
    events: list[NormalizedTrafficEvent],
    evidence_graph: dict[str, Any],
    qa: dict[str, Any],
    *,
    timestamp_warnings: list[str] | None = None,
) -> dict[str, Any]:
    """Assess evidence duplicates, source independence, quality, and observed/inferred split."""
    seen_ids: set[str] = set()
    dup_id_list: list[str] = []
    seen_digests: set[str] = set()
    dup_ids = 0
    dup_content = 0
    sources: set[str] = set()
    missing_ts_ids: list[str] = []

    for ev in events:
        if ev.event_id in seen_ids:
            dup_ids += 1
            dup_id_list.append(ev.event_id)
        seen_ids.add(ev.event_id)
        if not str(ev.timestamp or "").strip():
            missing_ts_ids.append(ev.event_id)
        digest = hashlib.sha256(
            json.dumps(
                {
                    "ts": ev.timestamp,
                    "src": ev.source_id,
                    "dst": ev.destination_id,
                    "proto": ev.protocol_label,
                    "meta": ev.metadata,
                },
                sort_keys=True,
                default=str,
            ).encode("utf-8")
        ).hexdigest()
        if digest in seen_digests:
            dup_content += 1
        seen_digests.add(digest)
        sources.add(ev.provenance)

    malformed_ts_ids = sorted(set(timestamp_warnings or []) - set(missing_ts_ids))
    edges = list(evidence_graph.get("edges") or [])
    observed_edges = sum(1 for e in edges if e.get("relation_kind") == "observed")
    inferred_edges = sum(1 for e in edges if e.get("relation_kind") == "inferred")
    missing_evidence: list[str] = []
    if not events:
        missing_evidence.append("no_source_events")
    if len(sources) < 2 and events:
        missing_evidence.append("single_source_provenance_only")
    if missing_ts_ids:
        missing_evidence.append("missing_timestamps_present")
    if malformed_ts_ids:
        missing_evidence.append("malformed_timestamps_present")

    contradicting_refs = sorted(
        {
            eid
            for clm in (qa.get("rejected_claims") or [])
            for eid in (clm.get("supporting_event_ids") or [])
        }
    )

    if not events:
        quality = "none"
    elif dup_ids == 0 and len(sources) >= 2 and not contradicting_refs and not malformed_ts_ids:
        quality = "high"
    elif contradicting_refs or dup_ids > 0 or malformed_ts_ids:
        quality = "low"
    else:
        quality = "medium"

    return {
        "total_events": len(events),
        "unique_event_ids": len(seen_ids),
        "duplicate_event_ids": dup_ids,
        "duplicate_event_id_list": sorted(set(dup_id_list)),
        "duplicate_content_count": dup_content,
        "independent_source_count": len(sources),
        "sources": sorted(sources),
        "missing_timestamp_event_ids": sorted(set(missing_ts_ids)),
        "malformed_timestamp_event_ids": malformed_ts_ids,
        "observed_relation_count": observed_edges,
        "inferred_relation_count": inferred_edges,
        "contradicting_evidence_refs": contradicting_refs,
        "missing_evidence": missing_evidence,
        "quality": quality,
    }


def analyze_agent_disagreements(v05_report: dict[str, Any]) -> list[dict[str, Any]]:
    """Detect legitimate disagreements across the 9 agents without overwriting findings."""
    disagreements: list[dict[str, Any]] = []
    qa = dict(v05_report.get("qa") or {})
    risk = dict(v05_report.get("risk_explanation") or {})
    agents = list(v05_report.get("agent_results") or [])

    if qa.get("verdict") == "reject" and risk.get("risk_tier") in {"high", "critical"}:
        disagreements.append({
            "type": "qa_vs_risk",
            "agents": ["network_qa", "network_risk_assessment"],
            "detail": (
                f"Risk assessment reported tier='{risk.get('risk_tier')}', while QA independently "
                f"rejected {qa.get('rejected_count', 0)} unsupported/contradicted claim(s)."
            ),
        })

    failed = [a["agent_id"] for a in agents if a.get("status") == "failed"]
    completed = [a["agent_id"] for a in agents if a.get("status") == "completed"]
    if failed and completed:
        disagreements.append({
            "type": "partial_agent_failure",
            "agents": failed,
            "detail": f"{len(failed)} agent(s) failed ({', '.join(failed)}); assessment relies on {len(completed)} completed agent(s).",
        })

    return disagreements


def run_independent_challenge(
    *,
    events_by_id: dict[str, NormalizedTrafficEvent],
    v05_report: dict[str, Any],
    disagreements: list[dict[str, Any]],
) -> dict[str, Any]:
    """Challenge conclusions independently (never grants operational authority)."""
    qa = dict(v05_report.get("qa") or {})
    risk = dict(v05_report.get("risk_explanation") or {})
    challenges: list[dict[str, str]] = []
    ref_audit = _audit_evidence_references(events_by_id=events_by_id, v05_report=v05_report)

    for clm in qa.get("rejected_claims") or []:
        reason = str(clm.get("qa_reason") or "rejected")
        if "unknown_event_ids" in reason:
            ctype = "fabricated_evidence_ref"
            outcome = "rejected"
        elif "contradicted_by_event_content" in reason:
            ctype = "uncorroborated_compromise_assumption"
            outcome = "rejected"
        else:
            ctype = "unsupported_claim"
            outcome = "rejected"
        challenges.append({
            "challenge_type": ctype,
            "claim_id": str(clm.get("claim_id") or "unknown"),
            "outcome": outcome,
            "reason": reason,
        })

    if ref_audit["unknown_report_refs"]:
        challenges.append({
            "challenge_type": "fabricated_evidence_ref",
            "claim_id": "report_evidence_refs",
            "outcome": "rejected",
            "reason": f"Report cited unknown event ID(s): {', '.join(ref_audit['unknown_report_refs'])}.",
        })

    for aid, bad_ids in sorted(ref_audit["unknown_agent_refs"].items()):
        challenges.append({
            "challenge_type": "fabricated_evidence_ref",
            "claim_id": f"agent:{aid}",
            "outcome": "rejected",
            "reason": f"Agent '{aid}' cited unknown event ID(s): {', '.join(bad_ids)}.",
        })

    for d in disagreements:
        challenges.append({
            "challenge_type": d["type"],
            "claim_id": "cross-agent",
            "outcome": "downgraded",
            "reason": d["detail"],
        })

    if risk.get("risk_tier") in {"high", "critical"} and float(risk.get("confidence", 0.0)) < 0.6:
        challenges.append({
            "challenge_type": "high_risk_low_confidence",
            "claim_id": "risk_assessment",
            "outcome": "downgraded",
            "reason": "High severity/risk is paired with low confidence; human review required.",
        })

    if not events_by_id:
        challenges.append({
            "challenge_type": "missing_evidence",
            "claim_id": "investigation",
            "outcome": "downgraded",
            "reason": "Zero source events available; insufficient evidence to draw conclusions.",
        })

    status = (
        "rejected"
        if any(c["outcome"] == "rejected" for c in challenges)
        else ("downgraded" if challenges else "accepted")
    )
    return {
        "challenge_status": status,
        "challenge_count": len(challenges),
        "challenges": challenges,
        "qa_verdict": qa.get("verdict"),
        "agent_ref_audit": ref_audit,
    }


def compute_evidence_weighted_consensus(
    *,
    evidence_intel: dict[str, Any],
    disagreements: list[dict[str, Any]],
    challenge: dict[str, Any],
    v05_report: dict[str, Any],
) -> dict[str, Any]:
    """Evidence-weighted consensus (does NOT simply average agent confidences)."""
    base = 0.0
    reasons: list[str] = []
    limitations: list[str] = []

    if evidence_intel["total_events"] == 0:
        return {
            "outcome": "insufficient_evidence",
            "evidence_status": "no_source_events",
            "weighted_confidence": 0.0,
            "supporting_evidence": [],
            "contradicting_evidence": [],
            "confidence_limitations": ["no_source_events_supplied"],
            "reasons": ["Insufficient evidence: zero source events present."],
        }

    # Start from evidence quality weight
    q_weights = {"high": 0.85, "medium": 0.72, "low": 0.45, "none": 0.0}
    base = q_weights.get(evidence_intel["quality"], 0.5)
    reasons.append(f"Base weight {base:.2f} from evidence quality '{evidence_intel['quality']}'.")

    # Source independence bonus
    if evidence_intel["independent_source_count"] >= 2:
        base = min(0.95, base + 0.08)
        reasons.append(f"Corroborated across {evidence_intel['independent_source_count']} independent provenance sources (+0.08).")
    else:
        limitations.append("single_provenance_source")

    # Observed vs inferred ratio adjustment
    obs = evidence_intel["observed_relation_count"]
    inf = evidence_intel["inferred_relation_count"]
    if inf > obs and (obs + inf) > 0:
        base = max(0.1, base - 0.1)
        limitations.append("inferred_edges_exceed_observed_edges")

    # Duplicate penalty
    if evidence_intel["duplicate_event_ids"] > 0 or evidence_intel["duplicate_content_count"] > 0:
        base = max(0.1, base - 0.08)
        limitations.append("duplicate_evidence_present")

    # Contradiction / challenge penalty
    if challenge["challenge_status"] == "rejected":
        base = max(0.1, base - 0.3)
        reasons.append("Penalty (-0.30): independent challenge rejected unsupported/contradicted claim(s).")
    elif challenge["challenge_status"] == "downgraded":
        base = max(0.1, base - 0.12)
        reasons.append("Penalty (-0.12): independent challenge downgraded conclusion.")

    # Missing context penalty
    if evidence_intel["missing_evidence"]:
        limitations.extend(evidence_intel["missing_evidence"])

    # Determine outcome honestly while distinguishing benign zero-finding runs from zero-event runs
    if disagreements or challenge["challenge_status"] == "rejected":
        outcome = "disputed"
        evidence_status = "findings_disputed"
    elif evidence_intel["quality"] == "none" or not v05_report.get("evidence_refs"):
        outcome = "insufficient_evidence"
        evidence_status = "no_rule_findings_in_supplied_events" if evidence_intel["total_events"] > 0 else "no_source_events"
        if evidence_intel["total_events"] > 0:
            reasons.append(
                f"{evidence_intel['total_events']} offline event(s) supplied, but no rule finding produced supporting evidence references."
            )
    else:
        outcome = "consensus"
        evidence_status = "findings_supported"

    return {
        "outcome": outcome,
        "evidence_status": evidence_status,
        "weighted_confidence": round(base, 3),
        "supporting_evidence": list(v05_report.get("evidence_refs") or []),
        "contradicting_evidence": list(evidence_intel.get("contradicting_evidence_refs") or []),
        "confidence_limitations": sorted(set(limitations)),
        "reasons": reasons,
    }


def build_explainable_risk_intelligence(
    *,
    v05_report: dict[str, Any],
    evidence_intel: dict[str, Any],
    consensus: dict[str, Any],
) -> dict[str, Any]:
    """Keep severity, confidence, evidence_strength, impact, uncertainty & priority separate."""
    r = dict(v05_report.get("risk_explanation") or {})
    severity = str(r.get("risk_tier") or "low")
    confidence = float(consensus["weighted_confidence"])
    impact_map = {"critical": "high", "high": "high", "medium": "moderate", "low": "low"}
    priority_map = {"critical": "p1_immediate_review", "high": "p2_elevated_review", "medium": "p3_standard_review", "low": "p4_monitor"}

    uncertainty = list(r.get("uncertainty_notes") or [])
    if consensus["outcome"] == "disputed":
        uncertainty.append("Assessment is disputed across agents or challenged by QA.")
    if consensus["confidence_limitations"]:
        uncertainty.append(f"Limitations: {', '.join(consensus['confidence_limitations'])}.")

    if severity in {"high", "critical"} and confidence < 0.6:
        divergence = (
            f"Severity is '{severity}' (potential impact='{impact_map.get(severity, 'high')}') while confidence is "
            f"{confidence:.3f} because of unresolved QA challenges, contradictions, or incomplete evidence."
        )
    elif severity == "low" and confidence >= 0.7:
        divergence = (
            f"Severity is 'low' with higher confidence ({confidence:.3f}) based on the supplied offline events; "
            "this reflects rule output on synthetic data, not a guarantee that unlogged threats are absent."
        )
    else:
        divergence = (
            f"Severity ('{severity}') measures potential rule-estimated impact independently from "
            f"evidence-weighted confidence ({confidence:.3f})."
        )

    return {
        "severity": severity,
        "risk_score": int(r.get("risk_score", 0)),
        "confidence": confidence,
        "evidence_strength": evidence_intel["quality"],
        "potential_impact": impact_map.get(severity, "low"),
        "uncertainty": uncertainty,
        "investigation_priority": priority_map.get(severity, "p4_monitor"),
        "risk_factors": list(r.get("risk_factors") or []),
        "risk_confidence_explanation": divergence,
    }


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
    challenge = run_independent_challenge(events_by_id=events_by_id, v05_report=v05_report, disagreements=disagreements)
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

    # Non-overwriting agent contributions map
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
        "history": [{"step": "v05_investigation", "report_id": v05_report["report_id"]}, {"step": "v06_decision_quality", "report_id": report_id}],
        "final_assessment": consensus["outcome"],
    }

    # Unified report separating observed facts, inferences & hypotheses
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

    db.add(
        GraphNodeRow(
            tenant_id=tenant_id,
            graph_scope=V06_REPORT_SCOPE,
            node_key=f"v06:{report_id}",
            node_type="v06_decision_report",
            label=f"V0.6 Decision ({consensus['outcome']}/{risk_intel['severity']})",
            evidence_ids=list(v05_report["evidence_refs"]),
            attributes=result,
        )
    )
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
    stmt = (
        select(GraphNodeRow)
        .where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == V06_REPORT_SCOPE,
            GraphNodeRow.node_type == "v06_decision_report",
        )
        .order_by(GraphNodeRow.created_at.desc())
        .offset(max(0, offset))
        .limit(max(1, min(limit, 100)))
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [dict(r.attributes or {}) for r in rows]


async def get_v06_report(db: AsyncSession, *, tenant_id: UUID, report_id: str) -> dict[str, Any] | None:
    stmt = select(GraphNodeRow).where(
        GraphNodeRow.tenant_id == tenant_id,
        GraphNodeRow.graph_scope == V06_REPORT_SCOPE,
        GraphNodeRow.node_key == f"v06:{report_id}",
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    return dict(row.attributes or {}) if row is not None else None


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
    report = await get_v06_report(db, tenant_id=tenant_id, report_id=report_id)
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
    db.add(
        GraphNodeRow(
            tenant_id=tenant_id,
            graph_scope=V12_ANALYST_NOTE_SCOPE,
            node_key=f"note:{report_id}:{note_id}",
            node_type="v12_analyst_note",
            label=f"Note ({status_val})",
            evidence_ids=[report_id],
            attributes=payload,
        )
    )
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
async def build_intelligence_memory_matches(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    report_id: str,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Return prior tenant-scoped reports matching provenance/outcome (never treated as current fact)."""
    current = await get_v06_report(db, tenant_id=tenant_id, report_id=report_id)
    if current is None:
        raise LookupError(f"Report '{report_id}' not found for this tenant.")
    cur_sources = set((current.get("evidence_intelligence") or {}).get("sources") or [])
    cur_sev = (current.get("risk_intelligence") or {}).get("severity")

    prior = await list_v06_reports(db, tenant_id=tenant_id, limit=50)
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
    reports = await list_v06_reports(db, tenant_id=tenant_id, limit=max(1, min(limit, 50)))
    sev_weight = {"critical": 60, "high": 45, "medium": 25, "low": 10}
    state_dist: dict[str, int] = {"open": 0, "investigating": 0, "reviewed": 0, "closed": 0}
    queue: list[dict[str, Any]] = []

    for r in reports:
        rid = str(r.get("report_id") or "")
        lc = await get_lifecycle_state(db, tenant_id=tenant_id, report_id=rid)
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


async def list_analyst_notes(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    report_id: str,
    limit: int = 50,
) -> list[dict[str, Any]]:
    report = await get_v06_report(db, tenant_id=tenant_id, report_id=report_id)
    if report is None:
        raise LookupError(f"Report '{report_id}' not found for this tenant.")
    stmt = (
        select(GraphNodeRow)
        .where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == V12_ANALYST_NOTE_SCOPE,
            GraphNodeRow.node_type == "v12_analyst_note",
            GraphNodeRow.node_key.like(f"note:{report_id}:%"),
        )
        .order_by(GraphNodeRow.created_at.desc())
        .limit(max(1, min(limit, 100)))
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [dict(r.attributes or {}) for r in rows]


async def get_lifecycle_state(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    report_id: str,
) -> dict[str, Any]:
    """Return current investigation lifecycle state and append-only revision history."""
    report = await get_v06_report(db, tenant_id=tenant_id, report_id=report_id)
    if report is None:
        raise LookupError(f"Report '{report_id}' not found for this tenant.")

    stmt = (
        select(GraphNodeRow)
        .where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == V13_LIFECYCLE_SCOPE,
            GraphNodeRow.node_type == "v13_lifecycle_decision",
            GraphNodeRow.node_key.like(f"lc:{report_id}:%"),
        )
        .order_by(GraphNodeRow.created_at.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    history = sorted([dict(r.attributes or {}) for r in rows], key=lambda h: int(h.get("seq", 0)))
    latest = history[-1] if history else None
    return {
        "report_id": report_id,
        "investigation_id": report.get("investigation_id"),
        "current_state": latest["to_state"] if latest else "open",
        "current_outcome": latest.get("review_outcome") if latest else None,
        "current_owner": latest.get("owner") if latest else None,
        "allowed_next_states": sorted(ALLOWED_LIFECYCLE_TRANSITIONS[latest["to_state"] if latest else "open"]),
        "revision_count": len(history),
        "history": history,
        "is_simulated": True,
        "enforcement_executed": False,
    }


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
    db.add(
        GraphNodeRow(
            tenant_id=tenant_id,
            graph_scope=V13_LIFECYCLE_SCOPE,
            node_key=f"lc:{report_id}:{seq:04d}:{decision_id}",
            node_type="v13_lifecycle_decision",
            label=f"{from_state} -> {target}",
            evidence_ids=refs or [report_id],
            attributes=record,
        )
    )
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
    report = await get_v06_report(db, tenant_id=tenant_id, report_id=report_id)
    if report is None:
        raise LookupError(f"Report '{report_id}' not found for this tenant.")
    stmt = (
        select(GraphNodeRow)
        .where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == V14_COPILOT_DECISION_SCOPE,
            GraphNodeRow.node_type == "v14_copilot_decision",
            GraphNodeRow.node_key.like(f"cop:{report_id}:%"),
        )
        .order_by(GraphNodeRow.created_at.desc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [dict(r.attributes or {}) for r in rows]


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
    report = await get_v06_report(db, tenant_id=tenant_id, report_id=report_id)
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
    db.add(
        GraphNodeRow(
            tenant_id=tenant_id,
            graph_scope=V14_COPILOT_DECISION_SCOPE,
            node_key=f"cop:{report_id}:{dec_id}",
            node_type="v14_copilot_decision",
            label=f"Copilot {dec_val} ({clean_step})",
            evidence_ids=[report_id],
            attributes=payload,
        )
    )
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
    current = await get_v06_report(db, tenant_id=tenant_id, report_id=report_id)
    if current is None:
        raise LookupError(f"Report '{report_id}' not found for this tenant.")
    cur_sources = set((current.get("evidence_intelligence") or {}).get("sources") or [])
    cur_sev = (current.get("risk_intelligence") or {}).get("severity")

    prior = await list_v06_reports(db, tenant_id=tenant_id, limit=50)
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
    reports = await list_v06_reports(db, tenant_id=tenant_id, limit=max(1, min(limit, 50)))
    sev_weight = {"critical": 60, "high": 45, "medium": 25, "low": 10}
    state_dist: dict[str, int] = {"open": 0, "investigating": 0, "reviewed": 0, "closed": 0}
    queue: list[dict[str, Any]] = []

    for r in reports:
        rid = str(r.get("report_id") or "")
        lc = await get_lifecycle_state(db, tenant_id=tenant_id, report_id=rid)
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
