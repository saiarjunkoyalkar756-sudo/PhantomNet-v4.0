"""Strict Pydantic models and state machine for Decision Governance (Phase E).

All response outcomes are strictly simulated (`is_simulated = True`).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

POLICY_VERSION = "governance-policy-v1.0"
GOVERNANCE_GRAPH_SCOPE = "governance_decisions"

DecisionStatus = Literal[
    "proposed",
    "evaluating",
    "awaiting_approval",
    "approved",
    "rejected",
    "simulated",
    "completed",
    "expired",
    "cancelled",
    "failed",
]

DecisionCategory = Literal[
    "traffic_review",
    "pattern_acknowledgement",
    "simulated_containment",
    "simulated_escalation",
    "no_action",
]

SimulatedOutcomeType = Literal[
    "recommendation_acknowledged",
    "review_requested",
    "simulated_containment_recorded",
    "simulated_escalation_recorded",
    "no_action_recommended",
    "simulation_failed",
]

ALLOWED_DECISION_TRANSITIONS: dict[str, frozenset[str]] = {
    "proposed": frozenset({"evaluating", "cancelled", "expired", "failed"}),
    "evaluating": frozenset({"awaiting_approval", "approved", "rejected", "cancelled", "expired", "failed"}),
    "awaiting_approval": frozenset({"approved", "rejected", "awaiting_approval", "cancelled", "expired", "failed"}),
    "approved": frozenset({"simulated", "cancelled", "failed"}),
    "rejected": frozenset({"completed"}),
    "simulated": frozenset({"completed", "failed"}),
    "completed": frozenset(),
    "expired": frozenset(),
    "cancelled": frozenset(),
    "failed": frozenset(),
}


class InvalidDecisionTransitionError(ValueError):
    """Raised when a decision attempts an invalid state transition."""


class SelfApprovalForbiddenError(PermissionError):
    """Raised when the proposing actor or an AI agent attempts to approve a decision."""


class DecisionConflictError(RuntimeError):
    """Raised on duplicate approvals or optimistic-concurrency version mismatches."""


def validate_decision_transition(current: str, target: str) -> str:
    allowed = ALLOWED_DECISION_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise InvalidDecisionTransitionError(
            f"Invalid decision transition from '{current}' to '{target}'."
        )
    return target


class DecisionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=256)
    description: str = Field(default="", max_length=4000)
    category: DecisionCategory = "traffic_review"
    source_task_id: UUID | None = None
    source_agent_id: UUID | None = None
    evidence_refs: list[str] = Field(default_factory=list, max_length=50)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    is_synthetic: bool = True
    proposed_by_agent: bool = False
    expires_at: datetime | None = None


class DecisionReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comment: str = Field(default="", max_length=2000)
    expected_version: int | None = Field(default=None, ge=1)


class PolicyEvaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str
    policy_version: str = POLICY_VERSION
    result: Literal["require_approval", "eligible_auto_ack", "denied"]
    risk_classification: Literal["low", "medium", "high"]
    matched_conditions: list[str]
    rejected_conditions: list[str]
    explanation: str
    evaluated_at: str


class SimulationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: SimulatedOutcomeType
    explanation: str
    is_simulated: Literal[True] = True
    executed_at: str
    metadata: dict[str, Any] = Field(default_factory=dict)
