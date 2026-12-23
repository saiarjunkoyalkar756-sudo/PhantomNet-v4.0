"""Persistent task lifecycle state machine and transition validator."""

from __future__ import annotations

TASK_STATES: tuple[str, ...] = (
    "created",
    "queued",
    "planning",
    "running",
    "waiting_for_input",
    "paused",
    "cancelling",
    "cancelled",
    "completed",
    "failed",
)

TERMINAL_STATES: frozenset[str] = frozenset({"cancelled", "completed", "failed"})

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "created": frozenset({"queued", "planning", "cancelling", "cancelled", "failed"}),
    "queued": frozenset({"planning", "running", "paused", "cancelling", "cancelled", "failed"}),
    "planning": frozenset({"running", "waiting_for_input", "paused", "cancelling", "completed", "failed"}),
    "running": frozenset({"planning", "waiting_for_input", "paused", "cancelling", "completed", "failed"}),
    "waiting_for_input": frozenset({"queued", "planning", "running", "paused", "cancelling", "cancelled", "failed"}),
    "paused": frozenset({"queued", "planning", "running", "cancelling", "cancelled", "failed"}),
    "cancelling": frozenset({"cancelled", "failed"}),
    "cancelled": frozenset({"queued"}),  # explicit retry
    "completed": frozenset(),
    "failed": frozenset({"queued"}),  # explicit retry
}


class InvalidLifecycleTransitionError(ValueError):
    """Raised when a task attempts an invalid state transition."""


def validate_transition(current_status: str, next_status: str) -> str:
    cur = (current_status or "").strip().lower()
    nxt = (next_status or "").strip().lower()
    if cur == "pending":
        cur = "created"
    if nxt not in TASK_STATES:
        raise InvalidLifecycleTransitionError(f"Unknown task state '{nxt}'.")
    allowed = ALLOWED_TRANSITIONS.get(cur, frozenset())
    if nxt not in allowed:
        raise InvalidLifecycleTransitionError(
            f"Invalid task transition from '{cur}' to '{nxt}'."
        )
    return nxt
