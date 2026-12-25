"""Tenant-scoped persistence and lifecycle service for SSH incidents (Stage 2).

Uses existing `GraphNodeRow` (`graph_scope="ssh_incident"`) and
`ExecutionEventRepository` — zero new DB migrations, zero live enforcement.

Lifecycle:
  detected (awaiting_human_approval)
    -> approved | rejected  (no self-approval when actor matches creator)
    -> simulated_blocked    (requires approved; zero live adapter calls)
    -> normal (rolled_back) (requires prior simulated_blocked)

Every transition appends a chained audit record (HMAC-signed when
`PHANTOMNET_CONTAINMENT_AUDIT_HMAC_KEY` or `PHANTOMNET_AUDIT_HMAC_KEY` is set).
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.audit_log_collector.integrity import GENESIS_HASH, append_record, verify_chain
from backend_api.governance.simulator import run_simulated_response
from backend_api.shared.database import GraphNodeRow
from backend_api.shared.execution_event_repository import ExecutionEventRepository
from backend_api.traffic_intel.ssh_detection import SshDetectionConfig, detect_ssh_incidents
from backend_api.traffic_intel.store import load_all_tenant_events

SSH_INCIDENT_SCOPE = "ssh_incident"
_NODE_TYPE = "ssh_incident"


def _utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _signing_key() -> tuple[str | None, str | None]:
    key = (
        os.getenv("PHANTOMNET_CONTAINMENT_AUDIT_HMAC_KEY", "").strip()
        or os.getenv("PHANTOMNET_AUDIT_HMAC_KEY", "").strip()
    )
    if len(key) < 32:
        return None, None
    key_id = os.getenv("PHANTOMNET_CONTAINMENT_AUDIT_HMAC_KEY_ID", "").strip() or "env-hmac-default"
    return key, key_id


def _append_audit_entry(
    attrs: dict[str, Any],
    *,
    actor: str,
    action: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    chain = list(attrs.get("audit_chain") or [])
    prev_hash = chain[-1]["record_hash"] if chain else GENESIS_HASH
    key, key_id = _signing_key()
    rec = append_record(
        record_id=f"ssh-inc:{attrs['incident_id']}:{len(chain) + 1}",
        actor_id=actor,
        action=action,
        payload=payload,
        previous_hash=prev_hash,
        signing_key=key,
        signature_key_id=key_id,
    )
    chain.append(rec.as_dict())
    attrs["audit_chain"] = chain
    attrs["audit_signed"] = bool(rec.signature)
    return attrs


async def _get_incident_row(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    incident_id: str,
) -> GraphNodeRow | None:
    stmt = select(GraphNodeRow).where(
        GraphNodeRow.tenant_id == tenant_id,
        GraphNodeRow.graph_scope == SSH_INCIDENT_SCOPE,
        GraphNodeRow.node_key == f"ssh:{incident_id}",
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def analyze_and_persist_ssh_incidents(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    actor: str,
    config: SshDetectionConfig | None = None,
) -> dict[str, Any]:
    events = await load_all_tenant_events(db, tenant_id=tenant_id)
    detection = detect_ssh_incidents(events, config=config)

    persisted: list[dict[str, Any]] = []
    for inc in detection["incidents"]:
        inc_id = inc["incident_id"]
        existing = await _get_incident_row(db, tenant_id=tenant_id, incident_id=inc_id)
        if existing is not None:
            persisted.append(dict(existing.attributes or {}))
            continue

        attrs: dict[str, Any] = {
            **inc,
            "created_by": actor,
            "created_at": _utc_iso(),
            "updated_at": _utc_iso(),
            "approval_state": "awaiting_human_approval",
            "approved_by": None,
            "approval_reason": None,
            "simulated_state": "normal",
            "last_simulation": None,
            "audit_chain": [],
            "audit_signed": False,
            "enforcement_enabled": False,
            "enforcement_executed": False,
            "is_simulated": True,
        }
        _append_audit_entry(
            attrs,
            actor=actor,
            action="ssh_incident.detected",
            payload={
                "incident_id": inc_id,
                "label": inc["label"],
                "severity": inc["severity"],
                "target": inc["proposal"]["target"],
                "compromise_suspected": inc["compromise_suspected"],
                "is_simulated": True,
                "enforcement_executed": False,
            },
        )
        db.add(
            GraphNodeRow(
                tenant_id=tenant_id,
                graph_scope=SSH_INCIDENT_SCOPE,
                node_key=f"ssh:{inc_id}",
                node_type=_NODE_TYPE,
                label=f"{inc['label']} ({inc['source_id']})",
                evidence_ids=list(inc["supporting_event_ids"]),
                attributes=attrs,
            )
        )
        await ExecutionEventRepository().append_event(
            db,
            tenant_id=tenant_id,
            actor=actor,
            action="ssh_incident.detected",
            message=f"Detected {inc['label']} ({inc['severity']}) for {inc['source_id']}",
            payload={"incident_id": inc_id, "severity": inc["severity"], "enforcement_executed": False},
        )
        persisted.append(attrs)

    await db.commit()
    return {
        "rule_set_version": detection["rule_set_version"],
        "password_spraying_status": detection["password_spraying_status"],
        "event_count": detection["event_count"],
        "incident_count": len(persisted),
        "items": persisted,
        "injection_flagged_event_ids": detection["injection_flagged_event_ids"],
        "enforcement_enabled": False,
        "enforcement_executed": False,
        "is_simulated": True,
    }


async def list_ssh_incidents(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    limit: int = 50,
) -> list[dict[str, Any]]:
    stmt = (
        select(GraphNodeRow)
        .where(
            GraphNodeRow.tenant_id == tenant_id,
            GraphNodeRow.graph_scope == SSH_INCIDENT_SCOPE,
            GraphNodeRow.node_type == _NODE_TYPE,
        )
        .order_by(GraphNodeRow.created_at.desc())
        .limit(max(1, min(limit, 200)))
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [dict(r.attributes or {}) for r in rows]


async def review_ssh_incident(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    incident_id: str,
    decision: str,
    actor: str,
    reason: str = "",
) -> dict[str, Any]:
    row = await _get_incident_row(db, tenant_id=tenant_id, incident_id=incident_id)
    if row is None:
        raise LookupError("SSH incident not found for this tenant.")
    attrs = dict(row.attributes or {})
    if attrs.get("approval_state") != "awaiting_human_approval":
        raise ValueError("Incident is no longer awaiting human approval.")
    if decision not in {"approve", "reject"}:
        raise ValueError("Decision must be 'approve' or 'reject'.")
    if decision == "approve" and actor == attrs.get("created_by"):
        raise PermissionError("SELF_APPROVAL_BLOCKED: A different operator must approve this incident.")

    new_state = "approved" if decision == "approve" else "rejected"
    attrs["approval_state"] = new_state
    attrs["approved_by"] = actor
    attrs["approval_reason"] = reason.strip()[:300]
    attrs["updated_at"] = _utc_iso()
    _append_audit_entry(
        attrs,
        actor=actor,
        action=f"ssh_incident.{new_state}",
        payload={
            "incident_id": incident_id,
            "decision": new_state,
            "reason": attrs["approval_reason"],
            "is_simulated": True,
            "enforcement_executed": False,
        },
    )
    row.attributes = dict(attrs)
    await db.commit()
    return attrs


async def simulate_ssh_incident(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    incident_id: str,
    actor: str,
) -> dict[str, Any]:
    row = await _get_incident_row(db, tenant_id=tenant_id, incident_id=incident_id)
    if row is None:
        raise LookupError("SSH incident not found for this tenant.")
    attrs = dict(row.attributes or {})
    if attrs.get("approval_state") != "approved":
        raise PermissionError("Simulated execution requires an approved incident.")
    if attrs.get("simulated_state") == "simulated_blocked":
        return attrs

    sim = run_simulated_response(
        category="simulated_containment",
        title=str(attrs.get("proposal", {}).get("target") or attrs.get("source_id")),
        evidence_count=len(attrs.get("supporting_event_ids") or []),
    )
    attrs["simulated_state"] = "simulated_blocked"
    attrs["last_simulation"] = sim.model_dump(mode="json")
    attrs["updated_at"] = _utc_iso()
    _append_audit_entry(
        attrs,
        actor=actor,
        action="ssh_incident.simulated",
        payload={
            "incident_id": incident_id,
            "simulated_state": "simulated_blocked",
            "is_simulated": True,
            "enforcement_executed": False,
        },
    )
    row.attributes = dict(attrs)
    await db.commit()
    return attrs


async def rollback_ssh_incident(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    incident_id: str,
    actor: str,
) -> dict[str, Any]:
    row = await _get_incident_row(db, tenant_id=tenant_id, incident_id=incident_id)
    if row is None:
        raise LookupError("SSH incident not found for this tenant.")
    attrs = dict(row.attributes or {})
    if attrs.get("simulated_state") != "simulated_blocked":
        raise PermissionError("Rollback requires a prior simulated containment state.")

    attrs["simulated_state"] = "normal"
    attrs["updated_at"] = _utc_iso()
    _append_audit_entry(
        attrs,
        actor=actor,
        action="ssh_incident.rolled_back",
        payload={
            "incident_id": incident_id,
            "simulated_state": "normal",
            "is_simulated": True,
            "enforcement_executed": False,
        },
    )
    row.attributes = dict(attrs)
    await db.commit()
    return attrs


async def get_ssh_incident_audit(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    incident_id: str,
) -> dict[str, Any]:
    row = await _get_incident_row(db, tenant_id=tenant_id, incident_id=incident_id)
    if row is None:
        raise LookupError("SSH incident not found for this tenant.")
    attrs = dict(row.attributes or {})
    chain = list(attrs.get("audit_chain") or [])
    key, key_id = _signing_key()
    valid = verify_chain(
        chain,
        signing_key=key if attrs.get("audit_signed") else None,
        require_signature=bool(attrs.get("audit_signed")),
        expected_key_id=key_id if attrs.get("audit_signed") else None,
    )
    return {
        "incident_id": incident_id,
        "audit_signed": bool(attrs.get("audit_signed")),
        "chain_length": len(chain),
        "chain_valid": valid,
        "records": chain,
        "enforcement_enabled": False,
        "enforcement_executed": False,
        "is_simulated": True,
    }
