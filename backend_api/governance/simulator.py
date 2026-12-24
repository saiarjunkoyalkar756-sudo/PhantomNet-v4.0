"""Harmless simulation-only response engine for Decision Governance (Phase E).

Never executes shell commands, network calls, firewall rules, or external actions.
Every output strictly sets `is_simulated = True`.
"""

from __future__ import annotations

from datetime import datetime, timezone

from backend_api.governance.models import SimulationResult


def run_simulated_response(*, category: str, title: str, evidence_count: int) -> SimulationResult:
    """Produce a deterministic simulated outcome with zero side effects."""
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    mapping = {
        "simulated_containment": (
            "simulated_containment_recorded",
            f"Simulated containment recorded for '{title}' using {evidence_count} evidence reference(s). "
            "No real network, host, or firewall change was executed.",
        ),
        "simulated_escalation": (
            "simulated_escalation_recorded",
            f"Simulated escalation recorded for '{title}'. No external notification or enforcement action was sent.",
        ),
        "traffic_review": (
            "review_requested",
            f"Human review outcome recorded for '{title}' ({evidence_count} evidence link(s)). Simulation only.",
        ),
        "pattern_acknowledgement": (
            "recommendation_acknowledged",
            f"Recommendation '{title}' acknowledged in simulation ledger.",
        ),
        "no_action": (
            "no_action_recommended",
            f"No action recommended for '{title}'. Recorded as simulated outcome.",
        ),
    }
    outcome, explanation = mapping.get(
        category,
        ("simulation_failed", f"Unknown category '{category}' could not be simulated."),
    )
    return SimulationResult(
        outcome=outcome,  # type: ignore[arg-type]
        explanation=explanation,
        is_simulated=True,
        executed_at=now_iso,
        metadata={"category": category, "evidence_count": evidence_count, "enforcement_executed": False},
    )
