"""Non-executing response provider registry and simulation ledger (Phase H).

Zero live firewall modifications, blocking, endpoint isolation, or external
infrastructure changes are implemented in this phase.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.shared.database import GraphNodeRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository

RESPONSE_GRAPH_SCOPE = "response_simulations"
_NODE_TYPE = "response_simulation"

_PROVIDERS: list[dict[str, Any]] = [
    {
        "provider_id": "simulator-provider",
        "name": "PhantomNet Simulation Provider",
        "capabilities": ["simulate_ack", "simulate_review", "simulate_containment", "simulate_escalation"],
        "status": "ready",
        "configured": True,
        "enforcement_enabled": False,
        "is_simulated": True,
        "description": "Non-executing response simulator recording hypothetical outcomes only.",
    },
    {
        "provider_id": "firewall-adapter",
        "name": "Firewall Policy Adapter (Contract)",
        "capabilities": ["block_ip", "unblock_ip"],
        "status": "not_configured",
        "configured": False,
        "enforcement_enabled": False,
        "is_simulated": True,
        "description": "Architectural contract only. Live enforcement requires explicit future approval and credentials.",
    },
    {
        "provider_id": "endpoint-adapter",
        "name": "Endpoint Isolation Adapter (Contract)",
        "capabilities": ["isolate_host", "release_host"],
        "status": "not_configured",
        "configured": False,
        "enforcement_enabled": False,
        "is_simulated": True,
        "description": "Architectural contract only. Not enabled or connected.",
    },
]


class ResponseSimulateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_id: str = Field(default="simulator-provider", min_length=1, max_length=64)
    action_type: str = Field(min_length=1, max_length=64)
    decision_id: str | None = Field(default=None, max_length=128)
    finding_id: str | None = Field(default=None, max_length=128)
    evidence_refs: list[str] = Field(default_factory=list, max_length=50)
    rationale: str = Field(default="", max_length=2000)


def list_response_providers() -> list[dict[str, Any]]:
    return list(_PROVIDERS)


async def record_response_simulation(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    body: ResponseSimulateRequest,
    actor: str,
    event_repo: ExecutionEventRepository | None = None,
) -> dict[str, Any]:
    """Record a strictly non-executing simulated response action and verification stub."""
    provider = next((p for p in _PROVIDERS if p["provider_id"] == body.provider_id), None)
    if provider is None:
        raise LookupError(f"Unknown response provider '{body.provider_id}'.")

    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    sim_id = f"rsim-{uuid4().hex[:12]}"
    attrs = {
        "provider_id": body.provider_id,
        "action_type": body.action_type,
        "decision_id": body.decision_id,
        "finding_id": body.finding_id,
        "rationale": body.rationale.strip(),
        "is_simulated": True,
        "enforcement_executed": False,
        "verification": {
            "verified": False,
            "status": "simulated_only",
            "note": "No live action was executed; verification of real blocking does not apply.",
        },
        "actor": actor,
        "created_at": now,
    }
    db.add(
        GraphNodeRow(
            tenant_id=tenant_id,
            graph_scope=RESPONSE_GRAPH_SCOPE,
            node_key=sim_id,
            node_type=_NODE_TYPE,
            label=f"Simulated: {body.action_type}",
            evidence_ids=list(dict.fromkeys(body.evidence_refs)),
            attributes=attrs,
        )
    )
    await db.flush()
    repo = event_repo or ExecutionEventRepository()
    await repo.append_event(
        db,
        tenant_id=tenant_id,
        actor=actor,
        action="response.simulated",
        message=f"Recorded simulated response '{body.action_type}' via '{body.provider_id}'.",
        payload={"simulation_id": sim_id, "is_simulated": True, "enforcement_executed": False},
    )
    return {"simulation_id": sim_id, "evidence_refs": list(dict.fromkeys(body.evidence_refs)), **attrs}


async def list_response_simulations(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    rows = (
        await db.execute(
            select(GraphNodeRow).where(
                GraphNodeRow.tenant_id == tenant_id,
                GraphNodeRow.graph_scope == RESPONSE_GRAPH_SCOPE,
                GraphNodeRow.node_type == _NODE_TYPE,
            )
        )
    ).scalars().all()
    items = [
        {"simulation_id": r.node_key, "evidence_refs": list(r.evidence_ids or []), **dict(r.attributes or {})}
        for r in rows
    ]
    items.sort(key=lambda x: (x.get("created_at") or "", x["simulation_id"]), reverse=True)
    return items[offset : offset + limit], len(items)
