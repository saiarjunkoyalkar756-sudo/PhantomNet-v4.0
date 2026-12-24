"""Deterministic policy evaluation engine for Decision Governance (Phase E).

LLM output can never bypass policy evaluation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from backend_api.governance.models import POLICY_VERSION, PolicyEvaluation

POLICIES: list[dict[str, Any]] = [
    {
        "policy_id": "pol-evidence-required",
        "version": POLICY_VERSION,
        "description": "High-impact simulated actions require at least one supporting evidence reference.",
    },
    {
        "policy_id": "pol-human-approval-gate",
        "version": POLICY_VERSION,
        "description": "Simulated containment, escalation, and low-confidence (<0.75) decisions require explicit human approval.",
    },
    {
        "policy_id": "pol-low-risk-ack",
        "version": POLICY_VERSION,
        "description": "No-action or high-confidence acknowledgement proposals remain reviewable and are simulated only.",
    },
]


def evaluate_decision_policy(
    *,
    category: str,
    confidence: float,
    evidence_refs: list[str],
    is_synthetic: bool,
) -> PolicyEvaluation:
    """Deterministically evaluate a proposed decision against versioned governance rules."""
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    matched: list[str] = []
    rejected: list[str] = []

    high_impact = category in {"simulated_containment", "simulated_escalation"}
    has_evidence = len(evidence_refs) > 0

    if high_impact:
        matched.append("category_is_high_impact")
        risk = "high"
    elif category == "traffic_review":
        matched.append("category_requires_review")
        risk = "medium"
    else:
        matched.append("category_is_low_impact")
        risk = "low"

    if has_evidence:
        matched.append("evidence_references_present")
    else:
        rejected.append("missing_supporting_evidence")

    if confidence < 0.75:
        matched.append("confidence_below_0_75")
    else:
        matched.append("confidence_at_least_0_75")

    if is_synthetic:
        matched.append("synthetic_source_flagged")

    # Deny high-impact proposals lacking any supporting evidence
    if high_impact and not has_evidence:
        return PolicyEvaluation(
            policy_id="pol-evidence-required",
            policy_version=POLICY_VERSION,
            result="denied",
            risk_classification=risk,
            matched_conditions=matched,
            rejected_conditions=rejected,
            explanation=(
                f"High-impact category '{category}' requires at least one supporting evidence reference."
            ),
            evaluated_at=now_iso,
        )

    # Require explicit human approval for high-impact, review, or low-confidence proposals
    if high_impact or category == "traffic_review" or confidence < 0.75:
        return PolicyEvaluation(
            policy_id="pol-human-approval-gate",
            policy_version=POLICY_VERSION,
            result="require_approval",
            risk_classification=risk,
            matched_conditions=matched,
            rejected_conditions=rejected,
            explanation=(
                f"Policy {POLICY_VERSION} requires explicit authenticated human approval "
                f"for category '{category}' (risk={risk}, confidence={confidence:.2f})."
            ),
            evaluated_at=now_iso,
        )

    return PolicyEvaluation(
        policy_id="pol-low-risk-ack",
        policy_version=POLICY_VERSION,
        result="eligible_auto_ack",
        risk_classification=risk,
        matched_conditions=matched,
        rejected_conditions=rejected,
        explanation=(
            f"Low-impact category '{category}' with confidence {confidence:.2f} is eligible "
            "for simulated acknowledgement only. No live action is performed."
        ),
        evaluated_at=now_iso,
    )
