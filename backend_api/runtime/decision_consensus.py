"""Pure deterministic decision-quality, consensus, challenge, and risk engines.

Extracted from `v06_decision_quality.py` (Layer E modularization) while
preserving exact signatures, deterministic SHA-256 content fingerprints,
and simulation-only safety semantics.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from backend_api.traffic_intel.models import NormalizedTrafficEvent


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
    bad_ts = len(
        set(evidence_intel.get("missing_timestamp_event_ids") or [])
        | set(evidence_intel.get("malformed_timestamp_event_ids") or [])
    )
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
        out.append(
            f"Events spanned {evidence_intel['independent_source_count']} independent provenance sources "
            f"({', '.join(evidence_intel['sources'])})."
        )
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

    q_weights = {"high": 0.85, "medium": 0.72, "low": 0.45, "none": 0.0}
    base = q_weights.get(evidence_intel["quality"], 0.5)
    reasons.append(f"Base weight {base:.2f} from evidence quality '{evidence_intel['quality']}'.")

    if evidence_intel["independent_source_count"] >= 2:
        base = min(0.95, base + 0.08)
        reasons.append(
            f"Corroborated across {evidence_intel['independent_source_count']} independent provenance sources (+0.08)."
        )
    else:
        limitations.append("single_provenance_source")

    obs = evidence_intel["observed_relation_count"]
    inf = evidence_intel["inferred_relation_count"]
    if inf > obs and (obs + inf) > 0:
        base = max(0.1, base - 0.1)
        limitations.append("inferred_edges_exceed_observed_edges")

    if evidence_intel["duplicate_event_ids"] > 0 or evidence_intel["duplicate_content_count"] > 0:
        base = max(0.1, base - 0.08)
        limitations.append("duplicate_evidence_present")

    if challenge["challenge_status"] == "rejected":
        base = max(0.1, base - 0.3)
        reasons.append("Penalty (-0.30): independent challenge rejected unsupported/contradicted claim(s).")
    elif challenge["challenge_status"] == "downgraded":
        base = max(0.1, base - 0.12)
        reasons.append("Penalty (-0.12): independent challenge downgraded conclusion.")

    if evidence_intel["missing_evidence"]:
        limitations.extend(evidence_intel["missing_evidence"])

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
    priority_map = {
        "critical": "p1_immediate_review",
        "high": "p2_elevated_review",
        "medium": "p3_standard_review",
        "low": "p4_monitor",
    }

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
