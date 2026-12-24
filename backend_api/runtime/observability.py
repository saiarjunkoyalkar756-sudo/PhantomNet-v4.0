"""Phase I4: Correlation/tracing context, Prometheus-compatible metrics, and execution budgets.

Zero mandatory external dependencies (no Prometheus server, OpenTelemetry collector,
or Redis required). Bounded metric labels only — never emits tenant IDs, user IDs,
API keys, or arbitrary task names as metric labels.
"""

from __future__ import annotations

import os
import threading
import uuid
from contextvars import ContextVar, Token
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.gateway_service.llm_client import scrub_sensitive_text
from backend_api.runtime.usage_service import BudgetExceededError, check_token_budget
from backend_api.shared.database import TaskSessionRow

# ---------------------------------------------------------------------------
# 1. Correlation / Trace Context
# ---------------------------------------------------------------------------

_TRACE_ID_VAR: ContextVar[str | None] = ContextVar("phantomnet_trace_id", default=None)


def new_trace_id() -> str:
    """Generate a compact correlation/trace ID safe for headers and event payloads."""
    return f"trc_{uuid.uuid4().hex[:24]}"


def get_trace_id() -> str | None:
    return _TRACE_ID_VAR.get()


def set_trace_id(trace_id: str | None) -> Token[str | None]:
    clean = str(trace_id).strip()[:128] if trace_id else None
    return _TRACE_ID_VAR.set(clean)


def reset_trace_id(token: Token[str | None]) -> None:
    _TRACE_ID_VAR.reset(token)


def ensure_trace_id(candidate: str | None = None) -> str:
    """Return candidate, active context trace ID, or a newly generated trace ID."""
    if candidate and str(candidate).strip():
        return str(candidate).strip()[:128]
    active = _TRACE_ID_VAR.get()
    if active:
        return active
    return new_trace_id()


def scrub_trace_payload(value: Any, *, max_depth: int = 5) -> Any:
    """Recursively redact sensitive strings (API keys, Bearer tokens) from trace payloads."""
    if max_depth <= 0:
        return "[truncated]"
    if isinstance(value, str):
        return scrub_sensitive_text(value)
    if isinstance(value, dict):
        return {
            str(k): (
                "[REDACTED]"
                if str(k).lower() in {"authorization", "api_key", "apikey", "password", "secret", "token"}
                else scrub_trace_payload(v, max_depth=max_depth - 1)
            )
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [scrub_trace_payload(item, max_depth=max_depth - 1) for item in value]
    return value


# ---------------------------------------------------------------------------
# 2. Thread-Safe Bounded-Label Prometheus-Compatible Metrics
# ---------------------------------------------------------------------------

_ALLOWED_TASK_STATUSES = frozenset({"completed", "failed", "cancelled", "budget_exhausted"})
_ALLOWED_LEASE_EVENTS = frozenset({"claimed", "expired", "recovered"})
_ALLOWED_PROVIDERS = frozenset({"openai", "gemini", "ollama", "other"})
_ALLOWED_PROVIDER_OUTCOMES = frozenset({"ok", "error", "fallback"})
_ALLOWED_BUDGET_REASONS = frozenset({"duration", "turns", "task_tokens", "tenant_tokens", "workflow_duration"})
_ALLOWED_DAG_OUTCOMES = frozenset({"completed", "failed", "cancelled", "budget_exhausted"})


def _normalize_label(value: str, allowed: frozenset[str], fallback: str = "other") -> str:
    norm = (value or "").strip().lower()
    return norm if norm in allowed else fallback


class RuntimeMetrics:
    """In-process thread-safe metrics registry exporting Prometheus text format 0.0.4."""

    def __init__(self, shared_state: Any | None = None) -> None:
        self._lock = threading.Lock()
        self._shared_state = shared_state
        self._tasks_total: dict[str, int] = {}
        self._lease_events_total: dict[str, int] = {}
        self._provider_calls_total: dict[tuple[str, str], int] = {}
        self._budget_exhausted_total: dict[str, int] = {}
        self._dag_executions_total: dict[str, int] = {}
        self._dag_duration_sum: float = 0.0
        self._dag_duration_count: int = 0
        self._planner_latency_sum: float = 0.0
        self._planner_latency_count: int = 0
        self._queue_depth: int = 0
        self._active_workers: int = 0

    def attach_shared_state(self, shared_state: Any | None) -> None:
        with self._lock:
            self._shared_state = shared_state

    def state_mode(self) -> str:
        with self._lock:
            ss = self._shared_state
        if ss is None:
            return "process_local_fallback"
        return str(ss.backend_mode())

    def inc_task(self, status: str) -> None:
        label = _normalize_label(status, _ALLOWED_TASK_STATUSES, "failed")
        with self._lock:
            self._tasks_total[label] = self._tasks_total.get(label, 0) + 1
            ss = self._shared_state
        if ss is not None:
            ss.inc_metric("tasks_total", label, 1)

    def inc_lease_event(self, event: str) -> None:
        label = _normalize_label(event, _ALLOWED_LEASE_EVENTS, "recovered")
        with self._lock:
            self._lease_events_total[label] = self._lease_events_total.get(label, 0) + 1
            ss = self._shared_state
        if ss is not None:
            ss.inc_metric("lease_events_total", label, 1)

    def inc_provider_call(self, provider: str, outcome: str) -> None:
        p = _normalize_label(provider, _ALLOWED_PROVIDERS, "other")
        o = _normalize_label(outcome, _ALLOWED_PROVIDER_OUTCOMES, "error")
        with self._lock:
            key = (p, o)
            self._provider_calls_total[key] = self._provider_calls_total.get(key, 0) + 1
            ss = self._shared_state
        if ss is not None:
            ss.inc_metric("provider_calls_total", f"{p}:{o}", 1)

    def inc_budget_exhausted(self, reason: str) -> None:
        label = _normalize_label(reason, _ALLOWED_BUDGET_REASONS, "duration")
        with self._lock:
            self._budget_exhausted_total[label] = self._budget_exhausted_total.get(label, 0) + 1
            ss = self._shared_state
        if ss is not None:
            ss.inc_metric("budget_exhausted_total", label, 1)

    def observe_dag_execution(self, outcome: str, duration_sec: float) -> None:
        label = _normalize_label(outcome, _ALLOWED_DAG_OUTCOMES, "failed")
        dur = max(0.0, float(duration_sec))
        with self._lock:
            self._dag_executions_total[label] = self._dag_executions_total.get(label, 0) + 1
            self._dag_duration_sum += dur
            self._dag_duration_count += 1
            ss = self._shared_state
        if ss is not None:
            ss.inc_metric("dag_executions_total", label, 1)

    def observe_planner_latency(self, duration_sec: float) -> None:
        dur = max(0.0, float(duration_sec))
        with self._lock:
            self._planner_latency_sum += dur
            self._planner_latency_count += 1

    def set_queue_depth(self, depth: int) -> None:
        with self._lock:
            self._queue_depth = max(0, int(depth))

    def set_active_workers(self, count: int) -> None:
        with self._lock:
            self._active_workers = max(0, int(count))

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            ss = self._shared_state
            tasks = dict(self._tasks_total)
            leases = dict(self._lease_events_total)
            providers = {f"{p}:{o}": c for (p, o), c in sorted(self._provider_calls_total.items())}
            budgets = dict(self._budget_exhausted_total)
            dags = dict(self._dag_executions_total)
            qd = self._queue_depth
            aw = self._active_workers
            d_sum, d_cnt = self._dag_duration_sum, self._dag_duration_count
            p_sum, p_cnt = self._planner_latency_sum, self._planner_latency_count
        if ss is not None:
            shared_tasks = ss.get_metrics("tasks_total")
            if shared_tasks:
                tasks = shared_tasks
            shared_leases = ss.get_metrics("lease_events_total")
            if shared_leases:
                leases = shared_leases
            shared_providers = ss.get_metrics("provider_calls_total")
            if shared_providers:
                providers = shared_providers
            shared_budgets = ss.get_metrics("budget_exhausted_total")
            if shared_budgets:
                budgets = shared_budgets
            shared_dags = ss.get_metrics("dag_executions_total")
            if shared_dags:
                dags = shared_dags
        return {
            "state_mode": self.state_mode(),
            "queue_depth": qd,
            "active_workers": aw,
            "tasks_total": tasks,
            "lease_events_total": leases,
            "provider_calls_total": providers,
            "budget_exhausted_total": budgets,
            "dag_executions_total": dags,
            "dag_duration_seconds": {
                "sum": round(d_sum, 6),
                "count": d_cnt,
            },
            "planner_latency_seconds": {
                "sum": round(p_sum, 6),
                "count": p_cnt,
                },
            }

    def render_prometheus(self) -> str:
        """Render all metrics in Prometheus text exposition format 0.0.4."""
        lines: list[str] = []
        with self._lock:
            lines.append("# HELP phantomnet_queue_depth Number of queued tasks waiting for execution.")
            lines.append("# TYPE phantomnet_queue_depth gauge")
            lines.append(f"phantomnet_queue_depth {self._queue_depth}")

            lines.append("# HELP phantomnet_active_workers Number of active runtime workers.")
            lines.append("# TYPE phantomnet_active_workers gauge")
            lines.append(f"phantomnet_active_workers {self._active_workers}")

            lines.append("# HELP phantomnet_tasks_total Total finished tasks by terminal status.")
            lines.append("# TYPE phantomnet_tasks_total counter")
            for status in sorted(self._tasks_total):
                lines.append(f'phantomnet_tasks_total{{status="{status}"}} {self._tasks_total[status]}')

            lines.append("# HELP phantomnet_lease_events_total Total worker lease lifecycle events.")
            lines.append("# TYPE phantomnet_lease_events_total counter")
            for ev in sorted(self._lease_events_total):
                lines.append(f'phantomnet_lease_events_total{{event="{ev}"}} {self._lease_events_total[ev]}')

            lines.append("# HELP phantomnet_provider_calls_total Total LLM provider calls by provider and outcome.")
            lines.append("# TYPE phantomnet_provider_calls_total counter")
            for (prov, out) in sorted(self._provider_calls_total):
                lines.append(
                    f'phantomnet_provider_calls_total{{provider="{prov}",outcome="{out}"}} '
                    f"{self._provider_calls_total[(prov, out)]}"
                )

            lines.append("# HELP phantomnet_budget_exhausted_total Total execution budget exhaustions by reason.")
            lines.append("# TYPE phantomnet_budget_exhausted_total counter")
            for reason in sorted(self._budget_exhausted_total):
                lines.append(
                    f'phantomnet_budget_exhausted_total{{reason="{reason}"}} {self._budget_exhausted_total[reason]}'
                )

            lines.append("# HELP phantomnet_dag_executions_total Total DAG workflow executions by outcome.")
            lines.append("# TYPE phantomnet_dag_executions_total counter")
            for out in sorted(self._dag_executions_total):
                lines.append(f'phantomnet_dag_executions_total{{outcome="{out}"}} {self._dag_executions_total[out]}')

            lines.append("# HELP phantomnet_dag_duration_seconds Cumulative DAG execution duration in seconds.")
            lines.append("# TYPE phantomnet_dag_duration_seconds summary")
            lines.append(f"phantomnet_dag_duration_seconds_sum {self._dag_duration_sum:.6f}")
            lines.append(f"phantomnet_dag_duration_seconds_count {self._dag_duration_count}")

            lines.append("# HELP phantomnet_planner_latency_seconds Cumulative planner latency in seconds.")
            lines.append("# TYPE phantomnet_planner_latency_seconds summary")
            lines.append(f"phantomnet_planner_latency_seconds_sum {self._planner_latency_sum:.6f}")
            lines.append(f"phantomnet_planner_latency_seconds_count {self._planner_latency_count}")

        return "\n".join(lines) + "\n"


runtime_metrics = RuntimeMetrics()


# ---------------------------------------------------------------------------
# 3. Configurable Execution Budgets
# ---------------------------------------------------------------------------


def _env_int(name: str, default: int | None) -> int | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    val = int(raw)
    return val if val > 0 else None


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    return max(0.05, float(raw))


class BudgetExhaustedError(BudgetExceededError):
    """Raised when any runtime execution budget (duration, turns, tokens, workflow) is exhausted."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class ExecutionBudget:
    max_task_duration_sec: float = 120.0
    max_workflow_duration_sec: float = 300.0
    max_agent_turns: int = 24
    max_task_tokens: int | None = None
    max_tenant_tokens: int | None = None

    @classmethod
    def from_env(cls) -> "ExecutionBudget":
        return cls(
            max_task_duration_sec=_env_float("PHANTOMNET_MAX_TASK_DURATION_SEC", 120.0),
            max_workflow_duration_sec=_env_float("PHANTOMNET_MAX_WORKFLOW_DURATION_SEC", 300.0),
            max_agent_turns=_env_int("PHANTOMNET_MAX_AGENT_TURNS", 24) or 24,
            max_task_tokens=_env_int("PHANTOMNET_MAX_TASK_TOKENS", None),
            max_tenant_tokens=_env_int("PHANTOMNET_MAX_TENANT_TOKENS", None),
        )

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> "ExecutionBudget":
        base = cls.from_env()
        if not raw:
            return base
        return cls(
            max_task_duration_sec=max(0.05, float(raw.get("max_task_duration_sec", base.max_task_duration_sec))),
            max_workflow_duration_sec=max(
                0.05, float(raw.get("max_workflow_duration_sec", base.max_workflow_duration_sec))
            ),
            max_agent_turns=max(1, int(raw.get("max_agent_turns", base.max_agent_turns))),
            max_task_tokens=(
                int(raw["max_task_tokens"]) if raw.get("max_task_tokens") is not None else base.max_task_tokens
            ),
            max_tenant_tokens=(
                int(raw["max_tenant_tokens"]) if raw.get("max_tenant_tokens") is not None else base.max_tenant_tokens
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_task_duration_sec": self.max_task_duration_sec,
            "max_workflow_duration_sec": self.max_workflow_duration_sec,
            "max_agent_turns": self.max_agent_turns,
            "max_task_tokens": self.max_task_tokens,
            "max_tenant_tokens": self.max_tenant_tokens,
        }


async def enforce_execution_budget(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    task: TaskSessionRow,
    budget: ExecutionBudget,
    turns_used: int = 0,
    elapsed_sec: float = 0.0,
    is_workflow: bool = False,
) -> dict[str, Any]:
    """Validate duration, turn, and token budgets against PostgreSQL single source of truth."""
    limit_sec = budget.max_workflow_duration_sec if is_workflow else budget.max_task_duration_sec
    if elapsed_sec > limit_sec:
        reason = "workflow_duration" if is_workflow else "duration"
        runtime_metrics.inc_budget_exhausted(reason)
        raise BudgetExhaustedError(
            reason,
            f"Execution time budget exceeded ({elapsed_sec:.2f}s > {limit_sec:.2f}s).",
        )

    if not is_workflow and turns_used >= budget.max_agent_turns:
        runtime_metrics.inc_budget_exhausted("turns")
        raise BudgetExhaustedError(
            "turns",
            f"Agent turn budget exceeded ({turns_used}/{budget.max_agent_turns}).",
        )

    try:
        token_usage = await check_token_budget(
            session,
            tenant_id=tenant_id,
            task_id=task.id,
            max_task_tokens=budget.max_task_tokens,
            max_tenant_tokens=budget.max_tenant_tokens,
        )
    except BudgetExceededError as exc:
        msg = str(exc)
        reason = "tenant_tokens" if "Tenant token budget" in msg else "task_tokens"
        runtime_metrics.inc_budget_exhausted(reason)
        raise BudgetExhaustedError(reason, msg) from exc

    return {
        "status": "within_budget",
        "elapsed_sec": round(elapsed_sec, 4),
        "turns_used": int(turns_used),
        "task_tokens": token_usage["task_tokens"],
        "tenant_tokens": token_usage["tenant_tokens"],
        "limits": budget.to_dict(),
    }
