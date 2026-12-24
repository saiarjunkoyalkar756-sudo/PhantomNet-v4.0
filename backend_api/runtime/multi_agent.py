"""Phase W: Multi-Agent Role Registry, Controlled Delegation & Structured Messaging.

Reuses existing PhantomNet persistence primitives (`TaskSessionRow`, `GraphNodeRow`,
`ExecutionEventRepository`, `observability`) — zero database migrations required.

All cybersecurity-oriented roles are strictly evidence-first and simulation-only:
no live network surveillance, no operational attack execution, and no automated
enforcement or self-approval.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.runtime.observability import ensure_trace_id, scrub_trace_payload
from backend_api.shared.database import GraphNodeRow, TaskSessionRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository

ROLE_REGISTRY_GRAPH_SCOPE = "agent_role_registry"
DELEGATION_GRAPH_SCOPE = "delegation"
AGENT_MESSAGE_GRAPH_SCOPE = "agent_message"

_ROLE_NODE_TYPE = "agent_role"
_DELEGATION_NODE_TYPE = "task_delegation"
_MESSAGE_NODE_TYPE = "agent_message"

ROLE_LIFECYCLE_STATES: frozenset[str] = frozenset(
    {"draft", "active", "paused", "deprecated", "archived"}
)
MESSAGE_TYPES: frozenset[str] = frozenset(
    {"request", "response", "finding", "handoff", "failure", "escalation"}
)
TERMINAL_TASK_STATUSES: frozenset[str] = frozenset(
    {"completed", "failed", "cancelled", "budget_exhausted"}
)

HARD_MAX_DELEGATION_DEPTH = 6
HARD_MAX_CHILDREN_PER_PARENT = 25
HARD_MAX_MESSAGE_HOPS = 12


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class MultiAgentError(ValueError):
    """Base error for Phase W multi-agent validation and governance failures."""


class DelegationForbiddenError(PermissionError):
    """Raised when a role or actor is not authorized to perform a delegation."""


class DelegationCycleError(MultiAgentError):
    """Raised when a delegation or message would create a circular loop."""


class DelegationBudgetError(MultiAgentError):
    """Raised when delegation exceeds depth, fanout, or budget constraints."""


@dataclass(frozen=True)
class DelegationPolicy:
    max_depth: int = 3
    max_children_per_parent: int = 8
    max_tokens_per_child: int = 4000
    max_duration_sec: int = 120
    max_message_hops: int = 8
    require_authorized_edge: bool = True

    def clamped(self) -> "DelegationPolicy":
        return DelegationPolicy(
            max_depth=max(1, min(self.max_depth, HARD_MAX_DELEGATION_DEPTH)),
            max_children_per_parent=max(1, min(self.max_children_per_parent, HARD_MAX_CHILDREN_PER_PARENT)),
            max_tokens_per_child=max(100, self.max_tokens_per_child),
            max_duration_sec=max(5, self.max_duration_sec),
            max_message_hops=max(1, min(self.max_message_hops, HARD_MAX_MESSAGE_HOPS)),
            require_authorized_edge=bool(self.require_authorized_edge),
        )


@dataclass(frozen=True)
class AgentRoleDefinition:
    role_key: str
    name: str
    description: str
    version: str
    capabilities: tuple[str, ...]
    allowed_delegate_roles: tuple[str, ...]
    default_budget: dict[str, int] = field(
        default_factory=lambda: {"max_tokens": 4000, "max_duration_sec": 120, "max_turns": 6}
    )
    requires_human_approval: bool = False
    can_self_approve: bool = False
    lifecycle_state: str = "active"
    is_builtin: bool = True
    simulation_only: bool = True

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["capabilities"] = list(self.capabilities)
        data["allowed_delegate_roles"] = list(self.allowed_delegate_roles)
        return data


# W4 — 11 Specialized Built-in Agent Roles (all non-operational / simulation-only)
BUILTIN_AGENT_ROLES: tuple[AgentRoleDefinition, ...] = (
    AgentRoleDefinition(
        role_key="orchestrator",
        name="Orchestrator Agent",
        description="Coordinates multi-step objectives, delegates bounded subtasks, tracks budgets, and aggregates results.",
        version="1.0.0",
        capabilities=("task:coordinate", "task:delegate", "budget:track", "report:aggregate"),
        allowed_delegate_roles=(
            "planner",
            "intelligence",
            "investigation",
            "evidence",
            "risk_analysis",
            "policy_evaluation",
            "recovery_planning",
            "knowledge_management",
            "quality_assurance",
            "reporting",
        ),
        default_budget={"max_tokens": 8000, "max_duration_sec": 300, "max_turns": 10},
    ),
    AgentRoleDefinition(
        role_key="planner",
        name="Planner Agent",
        description="Decomposes high-level goals into structured DAG or subtask plans using existing planner/failover runtime.",
        version="1.0.0",
        capabilities=("plan:decompose", "dag:validate", "task:delegate"),
        allowed_delegate_roles=("intelligence", "investigation", "evidence", "risk_analysis", "quality_assurance"),
    ),
    AgentRoleDefinition(
        role_key="intelligence",
        name="Intelligence Agent",
        description="Synthesizes structured synthetic intelligence observations and contextual signals (simulation-only).",
        version="1.0.0",
        capabilities=("intel:synthesize", "traffic:analyze_synthetic", "context:enrich"),
        allowed_delegate_roles=("evidence", "investigation"),
    ),
    AgentRoleDefinition(
        role_key="investigation",
        name="Investigation Agent",
        description="Correlates synthetic timelines, facts, and hypotheses across bounded investigation sessions.",
        version="1.0.0",
        capabilities=("investigation:correlate", "timeline:inspect", "hypothesis:draft"),
        allowed_delegate_roles=("evidence", "risk_analysis", "knowledge_management"),
    ),
    AgentRoleDefinition(
        role_key="evidence",
        name="Evidence Agent",
        description="Validates provenance chains, integrity metadata, and links structured evidence references.",
        version="1.0.0",
        capabilities=("evidence:link", "provenance:verify", "integrity:check"),
        allowed_delegate_roles=("knowledge_management",),
    ),
    AgentRoleDefinition(
        role_key="risk_analysis",
        name="Risk Analysis Agent",
        description="Assesses confidence, uncertainty, and synthetic impact scoring over collected evidence.",
        version="1.0.0",
        capabilities=("risk:score_synthetic", "uncertainty:quantify"),
        allowed_delegate_roles=("policy_evaluation", "evidence"),
    ),
    AgentRoleDefinition(
        role_key="policy_evaluation",
        name="Policy Evaluation Agent",
        description="Evaluates governance policies and human approval gates. Strictly forbidden from self-approving.",
        version="1.0.0",
        capabilities=("policy:evaluate", "approval:request"),
        allowed_delegate_roles=("recovery_planning", "reporting"),
        requires_human_approval=True,
        can_self_approve=False,
    ),
    AgentRoleDefinition(
        role_key="recovery_planning",
        name="Recovery Planning Agent",
        description="Drafts simulation-only resilience and recovery plans with explicit verification criteria.",
        version="1.0.0",
        capabilities=("recovery:plan_simulation", "verification:define"),
        allowed_delegate_roles=("quality_assurance", "reporting"),
        requires_human_approval=True,
        can_self_approve=False,
    ),
    AgentRoleDefinition(
        role_key="knowledge_management",
        name="Knowledge Management Agent",
        description="Curates tenant-scoped persistent memory, deduplication, and provenance-backed summaries.",
        version="1.0.0",
        capabilities=("memory:curate", "memory:deduplicate", "summary:provenance"),
        allowed_delegate_roles=(),
    ),
    AgentRoleDefinition(
        role_key="quality_assurance",
        name="Quality Assurance Agent",
        description="Reviews outputs for completeness, evidence grounding, simulation-only compliance, and accuracy.",
        version="1.0.0",
        capabilities=("qa:review", "compliance:check_simulation"),
        allowed_delegate_roles=("evidence",),
    ),
    AgentRoleDefinition(
        role_key="reporting",
        name="Reporting Agent",
        description="Generates structured, evidence-backed executive and operator reports with honest limitations.",
        version="1.0.0",
        capabilities=("report:generate", "findings:summarize"),
        allowed_delegate_roles=(),
    ),
)

_BUILTIN_MAP: dict[str, AgentRoleDefinition] = {r.role_key: r for r in BUILTIN_AGENT_ROLES}


def _normalize_role_key(role_key: str) -> str:
    clean = (role_key or "").strip().lower().replace("-", "_").replace(" ", "_")
    if not clean or len(clean) > 64:
        raise MultiAgentError("role_key must be a non-empty identifier up to 64 characters.")
    if not all(ch.isalnum() or ch == "_" for ch in clean):
        raise MultiAgentError("role_key may only contain letters, digits, and underscores.")
    return clean


async def list_agent_roles(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    include_archived: bool = False,
) -> list[dict[str, Any]]:
    """Return built-in specialized roles plus tenant-scoped custom registered roles."""
    by_key: dict[str, dict[str, Any]] = {r.role_key: r.to_dict() for r in BUILTIN_AGENT_ROLES}

    stmt = (
        select(GraphNodeRow)
        .where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == ROLE_REGISTRY_GRAPH_SCOPE,
            GraphNodeRow.node_type == _ROLE_NODE_TYPE,
        )
        .order_by(GraphNodeRow.updated_at.desc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    for row in rows:
        meta = dict(row.attributes or {})
        key = str(meta.get("role_key") or "").strip().lower()
        if not key:
            continue
        state = str(meta.get("lifecycle_state") or "active").lower()
        if not include_archived and state == "archived":
            by_key.pop(key, None)
            continue
        by_key[key] = {
            "id": str(row.id),
            "role_key": key,
            "name": row.label,
            "description": str(meta.get("description") or ""),
            "version": str(meta.get("version") or "1.0.0"),
            "capabilities": list(meta.get("capabilities") or []),
            "allowed_delegate_roles": list(meta.get("allowed_delegate_roles") or []),
            "default_budget": dict(meta.get("default_budget") or {"max_tokens": 4000, "max_duration_sec": 120, "max_turns": 6}),
            "requires_human_approval": bool(meta.get("requires_human_approval", False)),
            "can_self_approve": False,
            "lifecycle_state": state,
            "is_builtin": False,
            "simulation_only": True,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }
    return sorted(by_key.values(), key=lambda r: (0 if r["is_builtin"] else 1, r["role_key"]))


async def register_agent_role(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    role_key: str,
    name: str,
    description: str,
    capabilities: list[str],
    allowed_delegate_roles: list[str] | None = None,
    version: str = "1.0.0",
    default_budget: dict[str, int] | None = None,
    requires_human_approval: bool = False,
    lifecycle_state: str = "active",
    actor: str = "operator",
) -> dict[str, Any]:
    """Register or version-update a tenant-scoped agent role definition."""
    key = _normalize_role_key(role_key)
    if key in _BUILTIN_MAP:
        raise MultiAgentError(f"Built-in role '{key}' cannot be overwritten; register a custom role_key.")
    state = (lifecycle_state or "active").strip().lower()
    if state not in ROLE_LIFECYCLE_STATES:
        raise MultiAgentError(f"Invalid lifecycle_state '{state}'. Allowed: {sorted(ROLE_LIFECYCLE_STATES)}")
    if not (name or "").strip():
        raise MultiAgentError("Role name is required.")

    clean_caps = sorted({str(c).strip() for c in capabilities if str(c).strip()})
    clean_targets = sorted({_normalize_role_key(t) for t in (allowed_delegate_roles or []) if str(t).strip()})
    budget = {
        "max_tokens": max(100, int((default_budget or {}).get("max_tokens", 4000))),
        "max_duration_sec": max(5, int((default_budget or {}).get("max_duration_sec", 120))),
        "max_turns": max(1, int((default_budget or {}).get("max_turns", 6))),
    }

    node_key = f"role:{key}"
    stmt = select(GraphNodeRow).where(
        GraphNodeRow.tenant_id == tenant_id,
        GraphNodeRow.graph_scope == ROLE_REGISTRY_GRAPH_SCOPE,
        GraphNodeRow.node_key == node_key,
    )
    existing = (await db.execute(stmt)).scalar_one_or_none()
    meta = {
        "role_key": key,
        "description": (description or "").strip()[:1000],
        "version": (version or "1.0.0").strip()[:32],
        "capabilities": clean_caps,
        "allowed_delegate_roles": clean_targets,
        "default_budget": budget,
        "requires_human_approval": bool(requires_human_approval),
        "can_self_approve": False,
        "lifecycle_state": state,
        "simulation_only": True,
        "registered_by": actor,
        "updated_at": _utc_iso(),
    }

    if existing is None:
        row = GraphNodeRow(
            tenant_id=tenant_id,
            graph_scope=ROLE_REGISTRY_GRAPH_SCOPE,
            node_key=node_key,
            node_type=_ROLE_NODE_TYPE,
            label=name.strip()[:128],
            attributes=meta,
        )
        db.add(row)
        await db.flush()
    else:
        row = existing
        row.label = name.strip()[:128]
        row.attributes = meta
        row.updated_at = datetime.now(timezone.utc)
        await db.flush()

    return {
        "id": str(row.id),
        "role_key": key,
        "name": row.label,
        "description": meta["description"],
        "version": meta["version"],
        "capabilities": clean_caps,
        "allowed_delegate_roles": clean_targets,
        "default_budget": budget,
        "requires_human_approval": meta["requires_human_approval"],
        "can_self_approve": False,
        "lifecycle_state": state,
        "is_builtin": False,
        "simulation_only": True,
    }


async def _get_role_map(db: AsyncSession, *, tenant_id: UUID) -> dict[str, dict[str, Any]]:
    roles = await list_agent_roles(db, tenant_id=tenant_id, include_archived=True)
    return {r["role_key"]: r for r in roles}


async def _load_parent_task(db: AsyncSession, *, tenant_id: UUID, parent_task_id: UUID) -> TaskSessionRow:
    stmt = select(TaskSessionRow).where(
        TaskSessionRow.id == parent_task_id,
        TaskSessionRow.tenant_id == tenant_id,
    )
    task = (await db.execute(stmt)).scalar_one_or_none()
    if task is None:
        raise LookupError(f"Parent task '{parent_task_id}' not found in tenant scope.")
    return task


async def delegate_task(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    parent_task_id: UUID,
    from_role: str,
    to_role: str,
    goal: str,
    actor: str = "operator",
    idempotency_key: str | None = None,
    requested_budget: dict[str, int] | None = None,
    policy: DelegationPolicy | None = None,
) -> dict[str, Any]:
    """Create a governed, bounded child TaskSession delegated from a parent task."""
    pol = (policy or DelegationPolicy()).clamped()
    src_key = _normalize_role_key(from_role)
    dst_key = _normalize_role_key(to_role)
    if not (goal or "").strip():
        raise MultiAgentError("Delegated goal must be non-empty.")

    parent = await _load_parent_task(db, tenant_id=tenant_id, parent_task_id=parent_task_id)
    if parent.status in TERMINAL_TASK_STATUSES:
        raise MultiAgentError(f"Cannot delegate from parent task in terminal state '{parent.status}'.")

    roles = await _get_role_map(db, tenant_id=tenant_id)
    src_role = roles.get(src_key)
    dst_role = roles.get(dst_key)
    if src_role is None:
        raise MultiAgentError(f"Source role '{src_key}' is not registered.")
    if dst_role is None:
        raise MultiAgentError(f"Target role '{dst_key}' is not registered.")
    if src_role.get("lifecycle_state") != "active":
        raise DelegationForbiddenError(f"Source role '{src_key}' is '{src_role.get('lifecycle_state')}', not active.")
    if dst_role.get("lifecycle_state") != "active":
        raise DelegationForbiddenError(f"Target role '{dst_key}' is '{dst_role.get('lifecycle_state')}', not active.")

    # W5: Authorization check — edge must be allowed by source role policy
    if pol.require_authorized_edge and dst_key not in set(src_role.get("allowed_delegate_roles") or []):
        raise DelegationForbiddenError(
            f"Role '{src_key}' is not authorized to delegate to role '{dst_key}'."
        )

    parent_cp = dict(parent.checkpoint or {})
    parent_del = dict(parent_cp.get("delegation") or {})
    current_depth = int(parent_del.get("depth", 0))
    next_depth = current_depth + 1
    if next_depth > pol.max_depth:
        raise DelegationBudgetError(
            f"Delegation depth {next_depth} exceeds max_depth={pol.max_depth}."
        )

    # Cycle prevention: disallow delegating back to a role already active in the chain
    chain_roles = list(parent_del.get("role_chain") or [src_key])
    if dst_key in chain_roles:
        raise DelegationCycleError(
            f"Circular delegation blocked: role '{dst_key}' is already in chain {chain_roles}."
        )

    # Query existing delegation nodes for this parent
    existing_stmt = select(GraphNodeRow).where(
        GraphNodeRow.tenant_id == tenant_id,
        GraphNodeRow.graph_scope == DELEGATION_GRAPH_SCOPE,
        GraphNodeRow.node_type == _DELEGATION_NODE_TYPE,
    )
    existing_rows = (await db.execute(existing_stmt)).scalars().all()
    parent_children = [
        r for r in existing_rows if str((r.attributes or {}).get("parent_task_id")) == str(parent_task_id)
    ]

    # Idempotency / duplicate prevention
    clean_idem = (idempotency_key or "").strip()[:128] or None
    if clean_idem:
        for row in parent_children:
            if (row.attributes or {}).get("idempotency_key") == clean_idem:
                meta = dict(row.attributes or {})
                return {**meta, "id": str(row.id), "deduplicated": True}

    if len(parent_children) >= pol.max_children_per_parent:
        raise DelegationBudgetError(
            f"Parent task already has {len(parent_children)} delegated children (max={pol.max_children_per_parent})."
        )

    # Budget propagation: clamp child budget against policy and parent budget
    parent_budget = dict(parent_cp.get("budget") or {})
    child_defaults = dict(dst_role.get("default_budget") or {})
    req = dict(requested_budget or {})
    max_tokens = min(
        int(req.get("max_tokens", child_defaults.get("max_tokens", pol.max_tokens_per_child))),
        pol.max_tokens_per_child,
        int(parent_budget.get("max_tokens", pol.max_tokens_per_child)),
    )
    max_duration = min(
        int(req.get("max_duration_sec", child_defaults.get("max_duration_sec", pol.max_duration_sec))),
        pol.max_duration_sec,
        int(parent_budget.get("max_duration_sec", pol.max_duration_sec)),
    )
    if max_tokens <= 0 or max_duration <= 0:
        raise DelegationBudgetError("Parent task has insufficient remaining budget for delegation.")

    trace_id = ensure_trace_id(parent_cp.get("trace_id"))
    child_id = uuid4()
    new_chain = chain_roles + [dst_key]
    child_budget = {"max_tokens": max_tokens, "max_duration_sec": max_duration}

    child_task = TaskSessionRow(
        id=child_id,
        tenant_id=tenant_id,
        title=goal.strip()[:512],
        priority=parent.priority or "medium",
        status="pending",
        agent_key=dst_key,
        summary=f"Delegated from {src_key} ({parent_task_id}) by {actor}",
        checkpoint={
            "trace_id": trace_id,
            "budget": child_budget,
            "agent_role": dst_key,
            "delegation": {
                "parent_task_id": str(parent_task_id),
                "from_role": src_key,
                "to_role": dst_key,
                "depth": next_depth,
                "role_chain": new_chain,
                "idempotency_key": clean_idem,
                "requires_human_approval": bool(dst_role.get("requires_human_approval", False)),
                "can_self_approve": False,
                "simulation_only": True,
                "created_by": actor,
            },
        },
    )
    db.add(child_task)
    await db.flush()

    del_meta = {
        "parent_task_id": str(parent_task_id),
        "child_task_id": str(child_id),
        "from_role": src_key,
        "to_role": dst_key,
        "goal": goal.strip()[:500],
        "depth": next_depth,
        "role_chain": new_chain,
        "status": "queued",
        "trace_id": trace_id,
        "budget": child_budget,
        "idempotency_key": clean_idem,
        "requires_human_approval": bool(dst_role.get("requires_human_approval", False)),
        "can_self_approve": False,
        "created_by": actor,
        "created_at": _utc_iso(),
        "failure_reason": None,
        "simulation_only": True,
    }
    del_node = GraphNodeRow(
        tenant_id=tenant_id,
        graph_scope=DELEGATION_GRAPH_SCOPE,
        node_key=f"del:{parent_task_id}:{child_id}",
        node_type=_DELEGATION_NODE_TYPE,
        label=f"{src_key} -> {dst_key}",
        attributes=del_meta,
    )
    db.add(del_node)

    # Update parent checkpoint children list
    children_ids = list(parent_del.get("child_task_ids") or [])
    children_ids.append(str(child_id))
    parent_del["child_task_ids"] = children_ids
    parent_del.setdefault("depth", current_depth)
    parent_del.setdefault("role_chain", chain_roles)
    parent_cp["delegation"] = parent_del
    parent_cp["trace_id"] = trace_id
    parent.checkpoint = parent_cp

    repo = ExecutionEventRepository()
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="multi_agent.delegated",
        message=f"Delegated child task from {src_key} to {dst_key} (depth {next_depth})",
        task_id=parent_task_id,
        payload=scrub_trace_payload(
            {
                "child_task_id": str(child_id),
                "from_role": src_key,
                "to_role": dst_key,
                "depth": next_depth,
                "trace_id": trace_id,
                "budget": child_budget,
            }
        ),
    )
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=src_key,
        action="multi_agent.delegation_received",
        message=f"Received delegated task from {src_key}",
        task_id=child_id,
        payload=scrub_trace_payload(
            {
                "parent_task_id": str(parent_task_id),
                "from_role": src_key,
                "to_role": dst_key,
                "depth": next_depth,
                "trace_id": trace_id,
                "budget": child_budget,
            }
        ),
    )
    await db.flush()
    return {**del_meta, "id": str(del_node.id), "deduplicated": False}


async def cancel_delegation_tree(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    root_task_id: UUID,
    reason: str = "Parent task cancelled",
    actor: str = "operator",
) -> dict[str, Any]:
    """Cancel a parent task and propagate cancellation to all non-terminal descendants."""
    root = await _load_parent_task(db, tenant_id=tenant_id, parent_task_id=root_task_id)
    stmt = select(GraphNodeRow).where(
        GraphNodeRow.tenant_id == tenant_id,
        GraphNodeRow.graph_scope == DELEGATION_GRAPH_SCOPE,
        GraphNodeRow.node_type == _DELEGATION_NODE_TYPE,
    )
    all_del_nodes = (await db.execute(stmt)).scalars().all()

    children_by_parent: dict[str, list[GraphNodeRow]] = {}
    for node in all_del_nodes:
        pid = str((node.attributes or {}).get("parent_task_id") or "")
        children_by_parent.setdefault(pid, []).append(node)

    to_visit = [str(root_task_id)]
    visited: set[str] = set()
    cancelled_task_ids: list[str] = []
    repo = ExecutionEventRepository()

    while to_visit:
        cur = to_visit.pop(0)
        if cur in visited:
            continue
        visited.add(cur)
        cur_uuid = UUID(cur)
        task_row = (
            await db.execute(
                select(TaskSessionRow).where(
                    TaskSessionRow.id == cur_uuid,
                    TaskSessionRow.tenant_id == tenant_id,
                )
            )
        ).scalar_one_or_none()
        if task_row is not None and task_row.status not in TERMINAL_TASK_STATUSES:
            task_row.status = "cancelled"
            cp = dict(task_row.checkpoint or {})
            cp["cancellation_reason"] = reason
            cp["cancelled_by"] = actor
            cp["cancelled_at"] = _utc_iso()
            task_row.checkpoint = cp
            cancelled_task_ids.append(cur)
            await repo.append_event(
                db,
                tenant_id=tenant_id,
                actor=actor,
                action="multi_agent.delegation_cancelled",
                message=f"Cancelled delegation task: {reason}",
                task_id=cur_uuid,
                payload=scrub_trace_payload({"root_task_id": str(root_task_id), "reason": reason}),
            )

        for node in children_by_parent.get(cur, []):
            meta = dict(node.attributes or {})
            child_id = str(meta.get("child_task_id") or "")
            if str(meta.get("status") or "") not in TERMINAL_TASK_STATUSES:
                meta["status"] = "cancelled"
                meta["failure_reason"] = reason
                node.attributes = meta
            if child_id and child_id not in visited:
                to_visit.append(child_id)

    await db.flush()
    return {
        "root_task_id": str(root_task_id),
        "cancelled_task_ids": cancelled_task_ids,
        "cancelled_count": len(cancelled_task_ids),
        "reason": reason,
    }


async def send_agent_message(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    task_id: UUID,
    sender_role: str,
    recipient_role: str,
    message_type: str,
    payload: dict[str, Any],
    provenance: str = "multi_agent_runtime",
    parent_task_id: UUID | None = None,
    hop_count: int = 0,
    max_hops: int = 8,
) -> dict[str, Any]:
    """Send a structured, trace-propagated, secret-scrubbed inter-agent message."""
    src = _normalize_role_key(sender_role)
    dst = _normalize_role_key(recipient_role)
    mtype = (message_type or "").strip().lower()
    if mtype not in MESSAGE_TYPES:
        raise MultiAgentError(f"Invalid message_type '{mtype}'. Allowed: {sorted(MESSAGE_TYPES)}")
    if hop_count > min(max_hops, HARD_MAX_MESSAGE_HOPS):
        raise DelegationCycleError(
            f"Message hop_count {hop_count} exceeds max_hops={min(max_hops, HARD_MAX_MESSAGE_HOPS)}; possible recursive loop."
        )

    task = await _load_parent_task(db, tenant_id=tenant_id, parent_task_id=task_id)
    trace_id = ensure_trace_id((task.checkpoint or {}).get("trace_id"))
    scrubbed_payload = scrub_trace_payload(dict(payload or {}))

    msg_id = uuid4()
    meta = {
        "message_id": str(msg_id),
        "task_id": str(task_id),
        "parent_task_id": str(parent_task_id) if parent_task_id else None,
        "sender_role": src,
        "recipient_role": dst,
        "message_type": mtype,
        "trace_id": trace_id,
        "provenance": (provenance or "multi_agent_runtime").strip()[:128],
        "status": "recorded",
        "hop_count": int(hop_count),
        "payload": scrubbed_payload,
        "created_at": _utc_iso(),
    }
    node = GraphNodeRow(
        tenant_id=tenant_id,
        graph_scope=AGENT_MESSAGE_GRAPH_SCOPE,
        node_key=f"msg:{msg_id}",
        node_type=_MESSAGE_NODE_TYPE,
        label=f"{src} -> {dst} ({mtype})",
        attributes=meta,
    )
    db.add(node)

    repo = ExecutionEventRepository()
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=src,
        action="multi_agent.message_recorded",
        message=f"Agent message {src} -> {dst} ({mtype})",
        task_id=task_id,
        payload=scrub_trace_payload(
            {
                "message_id": str(msg_id),
                "sender_role": src,
                "recipient_role": dst,
                "message_type": mtype,
                "trace_id": trace_id,
                "hop_count": int(hop_count),
            }
        ),
    )
    await db.flush()
    return meta


async def list_delegations(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    parent_task_id: UUID | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """List tenant-scoped delegation edges enriched with live child task status."""
    stmt = (
        select(GraphNodeRow)
        .where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == DELEGATION_GRAPH_SCOPE,
            GraphNodeRow.node_type == _DELEGATION_NODE_TYPE,
        )
        .order_by(GraphNodeRow.created_at.desc())
        .limit(max(1, min(limit, 250)))
    )
    rows = (await db.execute(stmt)).scalars().all()
    items: list[dict[str, Any]] = []
    for row in rows:
        meta = dict(row.attributes or {})
        if parent_task_id and str(meta.get("parent_task_id")) != str(parent_task_id):
            continue
        child_id_raw = meta.get("child_task_id")
        if child_id_raw:
            try:
                child = (
                    await db.execute(
                        select(TaskSessionRow).where(
                            TaskSessionRow.id == UUID(str(child_id_raw)),
                            TaskSessionRow.tenant_id == tenant_id,
                        )
                    )
                ).scalar_one_or_none()
                if child is not None:
                    meta["status"] = child.status
            except ValueError:
                pass
        meta["id"] = str(row.id)
        items.append(meta)
    return items


async def list_agent_messages(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    task_id: UUID | None = None,
    trace_id: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """List tenant-scoped structured inter-agent messages."""
    stmt = (
        select(GraphNodeRow)
        .where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == AGENT_MESSAGE_GRAPH_SCOPE,
            GraphNodeRow.node_type == _MESSAGE_NODE_TYPE,
        )
        .order_by(GraphNodeRow.created_at.desc())
        .limit(max(1, min(limit, 250)))
    )
    rows = (await db.execute(stmt)).scalars().all()
    items: list[dict[str, Any]] = []
    for row in rows:
        meta = dict(row.attributes or {})
        if task_id and str(meta.get("task_id")) != str(task_id):
            continue
        if trace_id and str(meta.get("trace_id")) != trace_id:
            continue
        items.append(meta)
    return items
