# SPDX-License-Identifier: MIT
"""Tenant-scoped API routes for synthetic Traffic Intelligence (Phase C).

Every endpoint enforces authentication, RBAC, strict tenant isolation, and
`is_synthetic = True`. Live network traffic is never collected or accepted.
"""

from __future__ import annotations

from collections import Counter
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.core.response import success_response
from backend_api.iam_service.auth_methods import get_current_user
from backend_api.iam_service.policy import require_capability
from backend_api.shared.database import TaskSessionRow, User, get_db
from backend_api.traffic_intel.fixtures import generate_synthetic_dataset
from backend_api.traffic_intel.models import (
    RULE_VERSION,
    SeedScenarioRequest,
    SyntheticIngestRequest,
    TrafficAnalysisTaskRequest,
)
from backend_api.traffic_intel.store import (
    compute_tenant_intelligence,
    create_traffic_analysis_task,
    get_event_by_id,
    ingest_synthetic_events,
    list_filtered_events,
    reset_synthetic_events,
)

router = APIRouter(prefix="/api/platform/traffic-intelligence", tags=["Traffic Intelligence (Synthetic)"])


def _tenant_uuid(user: User) -> UUID:
    return UUID(str(user.tenant_id))


@router.get("/overview")
async def get_traffic_overview(
    window_seconds: int = Query(default=300, ge=60, le=3600),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """Overview metrics computed from persisted synthetic traffic events."""
    events, correlations, classifications, evidence = await compute_tenant_intelligence(
        db, tenant_id=_tenant_uuid(current_user), window_seconds=window_seconds
    )
    dist = dict(Counter(c.label for c in classifications))
    protocols = dict(Counter(e.protocol_label for e in events))
    return success_response(
        data={
            "is_synthetic": True,
            "data_source": "synthetic_fixtures_only",
            "rule_version": RULE_VERSION,
            "total_events": len(events),
            "normalized_events": len(events),
            "correlated_groups": len(correlations),
            "evidence_records": len(evidence),
            "classification_distribution": dist,
            "protocol_distribution": protocols,
            "processing_status": "ready" if events else "empty",
            "recent_events": [e.model_dump(mode="json") for e in events[:8]],
        }
    )


@router.post("/ingest", status_code=status.HTTP_201_CREATED)
async def ingest_events(
    body: SyntheticIngestRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Validate, normalize, and persist a batch of synthetic traffic events."""
    try:
        items = await ingest_synthetic_events(
            db,
            tenant_id=_tenant_uuid(current_user),
            raw_events=body.events,
            actor=str(getattr(current_user, "username", "operator")),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(
        data={
            "is_synthetic": True,
            "ingested_count": len(items),
            "items": [e.model_dump(mode="json") for e in items],
        }
    )


@router.post("/seed", status_code=status.HTTP_201_CREATED)
async def seed_synthetic_scenario(
    body: SeedScenarioRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Seed deterministic offline synthetic scenarios for this tenant."""
    fixtures = generate_synthetic_dataset(body.scenario)
    items = await ingest_synthetic_events(
        db,
        tenant_id=_tenant_uuid(current_user),
        raw_events=fixtures,
        actor=str(getattr(current_user, "username", "operator")),
    )
    return success_response(
        data={
            "is_synthetic": True,
            "scenario": body.scenario,
            "seeded_count": len(items),
        }
    )


@router.post("/reset")
async def reset_demo_data(
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Remove only this tenant's synthetic traffic events (immutable audit logs remain)."""
    removed = await reset_synthetic_events(
        db,
        tenant_id=_tenant_uuid(current_user),
        actor=str(getattr(current_user, "username", "operator")),
    )
    return success_response(data={"is_synthetic": True, "removed_count": removed})


@router.get("/events")
async def list_events(
    q: str = Query(default="", max_length=128),
    category: str | None = Query(default=None, max_length=64),
    protocol: str | None = Query(default=None, max_length=32),
    source_id: str | None = Query(default=None, max_length=128),
    destination_id: str | None = Query(default=None, max_length=128),
    scenario: str | None = Query(default=None, max_length=64),
    start_time: str | None = Query(default=None, max_length=64),
    end_time: str | None = Query(default=None, max_length=64),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    items, total = await list_filtered_events(
        db,
        tenant_id=_tenant_uuid(current_user),
        q=q,
        category=category,
        protocol=protocol,
        source_id=source_id,
        destination_id=destination_id,
        scenario=scenario,
        start_time=start_time,
        end_time=end_time,
        sort_dir=sort_dir,
        limit=limit,
        offset=offset,
    )
    return success_response(
        data={
            "is_synthetic": True,
            "items": [e.model_dump(mode="json") for e in items],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    )


@router.get("/events/{event_id}")
async def get_event_detail(
    event_id: str,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    ev = await get_event_by_id(db, tenant_id=_tenant_uuid(current_user), event_id=event_id)
    if ev is None:
        raise HTTPException(status_code=404, detail="Synthetic traffic event not found.")
    return success_response(data=ev.model_dump(mode="json"))


@router.get("/correlations")
async def list_correlations(
    window_seconds: int = Query(default=300, ge=60, le=3600),
    group_by: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    _, correlations, _, _ = await compute_tenant_intelligence(
        db, tenant_id=_tenant_uuid(current_user), window_seconds=window_seconds
    )
    if group_by:
        correlations = [c for c in correlations if c.group_by == group_by]
    total = len(correlations)
    page = correlations[offset : offset + limit]
    return success_response(
        data={
            "is_synthetic": True,
            "items": [c.model_dump(mode="json") for c in page],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    )


@router.get("/classifications")
async def list_classifications(
    window_seconds: int = Query(default=300, ge=60, le=3600),
    label: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    _, _, classifications, _ = await compute_tenant_intelligence(
        db, tenant_id=_tenant_uuid(current_user), window_seconds=window_seconds
    )
    if label:
        classifications = [c for c in classifications if c.label == label]
    total = len(classifications)
    page = classifications[offset : offset + limit]
    return success_response(
        data={
            "is_synthetic": True,
            "rule_version": RULE_VERSION,
            "items": [c.model_dump(mode="json") for c in page],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    )


@router.get("/classifications/{classification_id}")
async def get_classification_detail(
    classification_id: str,
    window_seconds: int = Query(default=300, ge=60, le=3600),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    events, correlations, classifications, evidence = await compute_tenant_intelligence(
        db, tenant_id=_tenant_uuid(current_user), window_seconds=window_seconds
    )
    item = next((c for c in classifications if c.classification_id == classification_id), None)
    if item is None:
        raise HTTPException(status_code=404, detail="Synthetic classification not found.")
    ev_by_id = {e.event_id: e.model_dump(mode="json") for e in events}
    supporting = [ev_by_id[eid] for eid in item.supporting_event_ids if eid in ev_by_id]
    linked_evidence = [evi.model_dump(mode="json") for evi in evidence if evi.classification_id == item.classification_id]
    linked_cor = next((g.model_dump(mode="json") for g in correlations if g.correlation_id == item.correlation_id), None)
    return success_response(
        data={
            "is_synthetic": True,
            "classification": item.model_dump(mode="json"),
            "supporting_events": supporting,
            "evidence": linked_evidence,
            "correlation": linked_cor,
        }
    )


@router.get("/evidence")
async def list_evidence(
    classification_id: str | None = Query(default=None, max_length=128),
    correlation_id: str | None = Query(default=None, max_length=128),
    window_seconds: int = Query(default=300, ge=60, le=3600),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    _, _, _, evidence = await compute_tenant_intelligence(
        db, tenant_id=_tenant_uuid(current_user), window_seconds=window_seconds
    )
    if classification_id:
        evidence = [e for e in evidence if e.classification_id == classification_id]
    if correlation_id:
        evidence = [e for e in evidence if e.correlation_id == correlation_id]
    total = len(evidence)
    page = evidence[offset : offset + limit]
    return success_response(
        data={
            "is_synthetic": True,
            "items": [e.model_dump(mode="json") for e in page],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    )


@router.post("/analyze", status_code=status.HTTP_201_CREATED)
async def create_analysis(
    body: TrafficAnalysisTaskRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Create a tenant-scoped agent analysis task for a deterministic synthetic finding."""
    try:
        result = await create_traffic_analysis_task(
            db,
            tenant_id=_tenant_uuid(current_user),
            actor=str(getattr(current_user, "username", "operator")),
            classification_id=body.classification_id,
            correlation_id=body.correlation_id,
            custom_title=body.title,
            agent_id=body.agent_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return success_response(data=result)


@router.get("/analyze/{task_id}")
async def get_analysis_status(
    task_id: UUID,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve status and deterministic/AI separation metadata for a traffic analysis task."""
    tid = _tenant_uuid(current_user)
    row = (
        await db.execute(
            select(TaskSessionRow).where(
                TaskSessionRow.id == task_id,
                TaskSessionRow.tenant_id == tid,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Traffic analysis task not found.")
    return success_response(
        data={
            "task_id": str(row.id),
            "status": row.status,
            "progress": row.progress,
            "title": row.title,
            "summary": row.summary,
            "is_synthetic": True,
            "checkpoint": dict(row.checkpoint or {}),
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }
    )


# ---------------------------------------------------------------------------
# Network & Traffic AI Intelligence Pillar (Simulation-Only)
# ---------------------------------------------------------------------------


@router.get("/network/agents")
async def list_network_agents_route(
    current_user: User = Depends(require_capability("alerts:read")),
):
    from backend_api.traffic_intel.network_intelligence import (
        NETWORK_INTELLIGENCE_VERSION,
        NETWORK_SPECIALIST_AGENTS,
        SYSTEM_GOVERNANCE_STATES,
    )

    return success_response(
        data={
            "engine_version": NETWORK_INTELLIGENCE_VERSION,
            "agent_count": len(NETWORK_SPECIALIST_AGENTS),
            "agents": [a.to_dict() for a in NETWORK_SPECIALIST_AGENTS],
            "governance_states": list(SYSTEM_GOVERNANCE_STATES),
            "live_telemetry_enabled": False,
            "enforcement_enabled": False,
        }
    )


@router.get("/network/analytics")
async def get_network_analytics_route(
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.traffic_intel.network_intelligence import (
        SYSTEM_GOVERNANCE_STATES,
        analyze_dns_metadata,
        analyze_network_behaviour,
        analyze_protocol_metadata,
        build_network_topology,
        compute_traffic_analytics,
        evaluate_data_quality,
    )
    from backend_api.traffic_intel.store import load_all_tenant_events

    tid = _tenant_uuid(current_user)
    events = await load_all_tenant_events(db, tenant_id=tid)
    return success_response(
        data={
            "is_synthetic": True,
            "live_telemetry_enabled": False,
            "enforcement_enabled": False,
            "governance_states": list(SYSTEM_GOVERNANCE_STATES),
            "data_quality": evaluate_data_quality(events),
            "traffic_analytics": compute_traffic_analytics(events),
            "dns_analytics": analyze_dns_metadata(events),
            "protocol_analytics": analyze_protocol_metadata(events),
            "behaviour_findings": analyze_network_behaviour(events, tenant_id=tid),
            "topology": build_network_topology(events),
        }
    )


@router.post("/network/analyze", status_code=status.HTTP_201_CREATED)
async def run_network_analysis_route(
    depth: Literal["A", "B", "C"] = Query(default="C"),
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    from backend_api.traffic_intel.network_intelligence import run_network_intelligence_analysis
    from backend_api.traffic_intel.store import load_all_tenant_events

    tid = _tenant_uuid(current_user)
    events = await load_all_tenant_events(db, tenant_id=tid)
    result = await run_network_intelligence_analysis(
        db,
        tenant_id=tid,
        events=events,
        depth=depth,
        actor=str(getattr(current_user, "username", "operator")),
    )
    await db.commit()
    return success_response(data=result)


@router.post("/replay", status_code=status.HTTP_201_CREATED)
async def replay_offline_logs_route(
    body: dict,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Import exported JSON log records or raw multi-source lines (read-only offline replay; zero live sniffing/blocking)."""
    import os
    from backend_api.traffic_intel.log_replay import parse_replay_records
    from backend_api.traffic_intel.unified_pipeline import ingest_unified_offline_lines

    tid = _tenant_uuid(current_user)
    actor = str(getattr(current_user, "username", "operator"))

    if "lines_by_source" in body:
        lbs = body.get("lines_by_source")
        if (
            not isinstance(lbs, dict)
            or not lbs
            or not all(isinstance(v, list) and all(isinstance(item, str) for item in v) for v in lbs.values())
            or not any(len(v) > 0 for v in lbs.values())
        ):
            raise HTTPException(
                status_code=422,
                detail="'lines_by_source' must be a non-empty mapping of source to line arrays.",
            )
        hmac_key = os.getenv("PHANTOMNET_ACCOUNT_TOKEN_HMAC_KEY") or None
        try:
            parsed = ingest_unified_offline_lines(lbs, tenant_id=tid, hmac_key=hmac_key)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        from backend_api.traffic_intel.models import SyntheticTrafficEventInput

        input_events = [
            SyntheticTrafficEventInput(
                event_id=ev.event_id,
                timestamp=ev.timestamp,
                source_id=ev.source_id,
                destination_id=ev.destination_id,
                protocol_label=ev.protocol_label,
                event_category=ev.event_category,
                direction=ev.direction,
                metadata=dict(ev.metadata or {}),
                is_synthetic=True,
                provenance=ev.provenance,
                scenario=ev.scenario,
            )
            for ev in parsed["events"]
        ]
        ingested = []
        if input_events:
            try:
                ingested = await ingest_synthetic_events(
                    db,
                    tenant_id=tid,
                    raw_events=input_events,
                    actor=actor,
                )
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            await db.commit()
        return success_response(
            data={
                "mode": "offline_unified_raw_replay",
                "schema_version": parsed["schema_version"],
                "enforcement_enabled": False,
                "enforcement_executed": False,
                "is_simulated": True,
                "can_self_approve": False,
                "accepted_count": len(ingested),
                "deduplicated_count": parsed["deduplicated_count"],
                "rejected_count": parsed["skipped_count"],
                "skipped_count": parsed["skipped_count"],
                "skipped_reasons": parsed["skipped_reasons"],
                "source_counts": parsed["source_counts"],
                "password_spraying_pseudonymization": parsed["password_spraying_pseudonymization"],
                "rejected": [],
            }
        )

    raw_records = body.get("records")
    if not isinstance(raw_records, list) or not raw_records:
        raise HTTPException(status_code=422, detail="'records' must be a non-empty JSON array.")
    source_format = str(body.get("source_format") or "auto").strip().lower()
    if source_format not in {"auto", "nginx", "suricata", "zeek", "firewall", "generic"}:
        raise HTTPException(status_code=422, detail="Unsupported source_format.")

    try:
        accepted, rejected = parse_replay_records(raw_records, source_format=source_format)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    ingested = []
    if accepted:
        ingested = await ingest_synthetic_events(
            db,
            tenant_id=tid,
            raw_events=accepted,
            actor=actor,
        )
        await db.commit()
    return success_response(
        data={
            "mode": "offline_log_replay",
            "enforcement_enabled": False,
            "enforcement_executed": False,
            "accepted_count": len(ingested),
            "rejected_count": len(rejected),
            "rejected": rejected,
        }
    )


@router.post("/ssh/analyze", status_code=status.HTTP_201_CREATED)
async def analyze_ssh_incidents_route(
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Run deterministic SSH rules over persisted tenant events and persist incidents (simulation-only)."""
    from backend_api.traffic_intel.ssh_incident_service import analyze_and_persist_ssh_incidents

    result = await analyze_and_persist_ssh_incidents(
        db,
        tenant_id=_tenant_uuid(current_user),
        actor=str(getattr(current_user, "username", None) or getattr(current_user, "email", "operator")),
    )
    return success_response(data=result)


@router.get("/ssh/incidents")
async def list_ssh_incidents_route(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """List tenant-scoped SSH incidents with timeline, evidence, QA, proposal, and approval state."""
    from backend_api.traffic_intel.ssh_incident_service import list_ssh_incidents

    items = await list_ssh_incidents(db, tenant_id=_tenant_uuid(current_user), limit=limit)
    return success_response(
        data={
            "items": items,
            "total": len(items),
            "enforcement_enabled": False,
            "enforcement_executed": False,
            "is_simulated": True,
        }
    )


@router.post("/ssh/incidents/{incident_id}/review")
async def review_ssh_incident_route(
    incident_id: str,
    body: dict,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Human approve/reject gate (blocks self-approval)."""
    from backend_api.traffic_intel.ssh_incident_service import review_ssh_incident

    decision = str(body.get("decision") or "").strip().lower()
    reason = str(body.get("reason") or "")
    actor = str(getattr(current_user, "username", None) or getattr(current_user, "email", "operator"))
    try:
        item = await review_ssh_incident(
            db,
            tenant_id=_tenant_uuid(current_user),
            incident_id=incident_id,
            decision=decision,
            actor=actor,
            reason=reason,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(data=item)


@router.post("/ssh/incidents/{incident_id}/simulate")
async def simulate_ssh_incident_route(
    incident_id: str,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Execute simulation-only containment (requires approved incident; zero live adapter calls)."""
    from backend_api.traffic_intel.ssh_incident_service import simulate_ssh_incident

    actor = str(getattr(current_user, "username", None) or getattr(current_user, "email", "operator"))
    try:
        item = await simulate_ssh_incident(
            db,
            tenant_id=_tenant_uuid(current_user),
            incident_id=incident_id,
            actor=actor,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return success_response(data=item)


@router.post("/ssh/incidents/{incident_id}/rollback")
async def rollback_ssh_incident_route(
    incident_id: str,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Rollback simulated containment state back to normal."""
    from backend_api.traffic_intel.ssh_incident_service import rollback_ssh_incident

    actor = str(getattr(current_user, "username", None) or getattr(current_user, "email", "operator"))
    try:
        item = await rollback_ssh_incident(
            db,
            tenant_id=_tenant_uuid(current_user),
            incident_id=incident_id,
            actor=actor,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return success_response(data=item)


@router.get("/ssh/incidents/{incident_id}/audit")
async def get_ssh_incident_audit_route(
    incident_id: str,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """Return tamper-evident audit chain and verification result for an SSH incident."""
    from backend_api.traffic_intel.ssh_incident_service import get_ssh_incident_audit

    try:
        data = await get_ssh_incident_audit(
            db,
            tenant_id=_tenant_uuid(current_user),
            incident_id=incident_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return success_response(data=data)


@router.post("/intrusion/analyze")
async def analyze_intrusion_chains_route(
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """Run deterministic Stage 5 detectors (SSH, web, scan, exfil, attack chains) over tenant events."""
    from backend_api.traffic_intel.intrusion_detectors import correlate_attack_chains
    from backend_api.traffic_intel.store import load_all_tenant_events

    events = await load_all_tenant_events(db, tenant_id=_tenant_uuid(current_user))
    result = correlate_attack_chains(events)
    return success_response(data=result)


@router.post("/core/analyze", status_code=status.HTTP_201_CREATED)
async def run_unified_core_route(
    use_llm: bool = Query(default=False),
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Run the V0.4 Unified Intelligence & Autonomous Defence Core over tenant events."""
    from backend_api.runtime.defence_core import run_unified_defence_core
    from backend_api.traffic_intel.store import load_all_tenant_events

    tid = _tenant_uuid(current_user)
    events = await load_all_tenant_events(db, tenant_id=tid)
    actor = str(getattr(current_user, "username", None) or getattr(current_user, "email", "operator"))
    result = await run_unified_defence_core(db, tenant_id=tid, events=events, actor=actor, use_llm=use_llm)
    return success_response(data=result)


@router.get("/core/runs")
async def list_unified_core_runs_route(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """List persisted V0.4.1 9-agent defence-core runs for the authenticated tenant."""
    from backend_api.runtime.defence_core import list_defence_core_runs

    items = await list_defence_core_runs(db, tenant_id=_tenant_uuid(current_user), limit=limit)
    return success_response(
        data={
            "items": items,
            "total": len(items),
            "enforcement_enabled": False,
            "enforcement_executed": False,
            "is_simulated": True,
        }
    )


@router.post("/v05/investigate", status_code=status.HTTP_201_CREATED)
async def run_v05_investigation_route(
    use_llm: bool = Query(default=False),
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Run the V0.5 Advanced Threat Intelligence & Investigation Engine over tenant events."""
    from backend_api.runtime.v05_investigation_engine import run_v05_investigation
    from backend_api.traffic_intel.store import load_all_tenant_events

    tid = _tenant_uuid(current_user)
    events = await load_all_tenant_events(db, tenant_id=tid)
    actor = str(getattr(current_user, "username", None) or getattr(current_user, "email", "operator"))
    report = await run_v05_investigation(db, tenant_id=tid, events=events, actor=actor, use_llm=use_llm)
    return success_response(data=report)


@router.get("/v05/reports")
async def list_v05_reports_route(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """List persisted V0.5 investigation reports for the authenticated tenant."""
    from backend_api.runtime.v05_investigation_engine import list_v05_reports

    items = await list_v05_reports(db, tenant_id=_tenant_uuid(current_user), limit=limit, offset=offset)
    return success_response(
        data={
            "items": items,
            "total": len(items),
            "limit": limit,
            "offset": offset,
            "enforcement_enabled": False,
            "enforcement_executed": False,
            "is_simulated": True,
        }
    )


@router.get("/v05/reports/{report_id}")
async def get_v05_report_route(
    report_id: str,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """Fetch a single tenant-scoped V0.5 investigation report."""
    from backend_api.runtime.v05_investigation_engine import get_v05_report

    report = await get_v05_report(db, tenant_id=_tenant_uuid(current_user), report_id=report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="V0.5 investigation report not found for this tenant.")
    return success_response(data=report)


@router.post("/v06/analyze", status_code=status.HTTP_201_CREATED)
async def run_v06_decision_quality_route(
    use_llm: bool = Query(default=False),
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Run the V0.6 Unified AI Defence Intelligence & Decision Quality Engine."""
    from backend_api.runtime.v06_decision_quality import run_v06_decision_quality
    from backend_api.traffic_intel.store import load_all_tenant_events

    tid = _tenant_uuid(current_user)
    events = await load_all_tenant_events(db, tenant_id=tid)
    actor = str(getattr(current_user, "username", None) or getattr(current_user, "email", "operator"))
    report = await run_v06_decision_quality(db, tenant_id=tid, events=events, actor=actor, use_llm=use_llm)
    return success_response(data=report)


@router.get("/v06/reports")
async def list_v06_reports_route(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """List persisted V0.6 decision-quality reports for the authenticated tenant."""
    from backend_api.runtime.v06_decision_quality import list_v06_reports

    items = await list_v06_reports(db, tenant_id=_tenant_uuid(current_user), limit=limit, offset=offset)
    return success_response(
        data={
            "items": items,
            "total": len(items),
            "limit": limit,
            "offset": offset,
            "enforcement_enabled": False,
            "enforcement_executed": False,
            "is_simulated": True,
        }
    )


@router.get("/v06/reports/{report_id}")
async def get_v06_report_route(
    report_id: str,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve a single tenant-scoped V0.6 decision-quality report."""
    from backend_api.runtime.v06_decision_quality import get_v06_report

    report = await get_v06_report(db, tenant_id=_tenant_uuid(current_user), report_id=report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="V0.6 decision report not found for this tenant.")
    return success_response(data=report)


@router.get("/v06/reports/{report_id}/notes")
async def list_v12_analyst_notes_route(
    report_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """List tenant-scoped analyst review notes for a V0.6/V0.7 report."""
    from backend_api.runtime.v06_decision_quality import list_analyst_notes

    try:
        items = await list_analyst_notes(
            db, tenant_id=_tenant_uuid(current_user), report_id=report_id, limit=limit
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return success_response(data={"items": items, "total": len(items), "is_simulated": True, "enforcement_executed": False})


@router.post("/v06/reports/{report_id}/notes", status_code=status.HTTP_201_CREATED)
async def create_v12_analyst_note_route(
    report_id: str,
    payload: dict = Body(...),
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Record a tenant-scoped analyst review note for a V0.6/V0.7 report."""
    from backend_api.runtime.v06_decision_quality import record_analyst_note

    actor = str(getattr(current_user, "username", None) or getattr(current_user, "email", "analyst"))
    try:
        record = await record_analyst_note(
            db,
            tenant_id=_tenant_uuid(current_user),
            report_id=report_id,
            actor=actor,
            note=str(payload.get("note") or ""),
            review_status=str(payload.get("review_status") or "needs_review"),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(data=record)


@router.get("/v06/reports/{report_id}/lifecycle")
async def get_v13_lifecycle_route(
    report_id: str,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """Fetch current investigation lifecycle state and append-only decision history."""
    from backend_api.runtime.v06_decision_quality import get_lifecycle_state

    try:
        data = await get_lifecycle_state(db, tenant_id=_tenant_uuid(current_user), report_id=report_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return success_response(data=data)


@router.post("/v06/reports/{report_id}/lifecycle", status_code=status.HTTP_201_CREATED)
async def post_v13_lifecycle_transition_route(
    report_id: str,
    payload: dict = Body(...),
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Append an immutable investigation lifecycle transition decision."""
    from backend_api.runtime.v06_decision_quality import record_lifecycle_transition

    actor = str(getattr(current_user, "username", None) or getattr(current_user, "email", "analyst"))
    try:
        data = await record_lifecycle_transition(
            db,
            tenant_id=_tenant_uuid(current_user),
            report_id=report_id,
            actor=actor,
            to_state=str(payload.get("to_state") or ""),
            reason=str(payload.get("reason") or ""),
            review_outcome=payload.get("review_outcome"),
            owner=payload.get("owner"),
            evidence_refs=payload.get("evidence_refs"),
            closure_summary=payload.get("closure_summary"),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(data=data)


@router.get("/v06/reports/{report_id}/copilot")
async def get_v14_copilot_route(
    report_id: str,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """Return deterministic offline analyst copilot view and persisted analyst decisions."""
    from backend_api.runtime.v06_decision_quality import (
        build_investigation_copilot,
        get_v06_report,
        list_copilot_decisions,
    )

    tid = _tenant_uuid(current_user)
    report = await get_v06_report(db, tenant_id=tid, report_id=report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="V0.6 decision report not found for this tenant.")
    copilot = build_investigation_copilot(report)
    copilot["decisions"] = await list_copilot_decisions(db, tenant_id=tid, report_id=report_id)
    return success_response(data=copilot)


@router.post("/v06/reports/{report_id}/copilot/decisions", status_code=status.HTTP_201_CREATED)
async def post_v14_copilot_decision_route(
    report_id: str,
    payload: dict = Body(...),
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    """Record an analyst accept/reject/challenge decision on a copilot recommendation."""
    from backend_api.runtime.v06_decision_quality import record_copilot_decision

    actor = str(getattr(current_user, "username", None) or getattr(current_user, "email", "analyst"))
    try:
        record = await record_copilot_decision(
            db,
            tenant_id=_tenant_uuid(current_user),
            report_id=report_id,
            actor=actor,
            step_id=str(payload.get("step_id") or ""),
            decision=str(payload.get("decision") or ""),
            rationale=str(payload.get("rationale") or ""),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(data=record)


@router.get("/v06/orchestration")
async def get_v15_orchestration_route(
    limit: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """Return prioritized unified investigation queue and lifecycle distribution."""
    from backend_api.runtime.v06_decision_quality import get_orchestration_overview

    data = await get_orchestration_overview(db, tenant_id=_tenant_uuid(current_user), limit=limit)
    return success_response(data=data)


@router.get("/v06/reports/{report_id}/memory")
async def get_v15_intelligence_memory_route(
    report_id: str,
    limit: int = Query(default=5, ge=1, le=20),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    """Return tenant-scoped historical intelligence memory matches (never treated as current fact)."""
    from backend_api.runtime.v06_decision_quality import build_intelligence_memory_matches

    try:
        items = await build_intelligence_memory_matches(
            db, tenant_id=_tenant_uuid(current_user), report_id=report_id, limit=limit
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return success_response(data={"items": items, "total": len(items), "historical_only": True, "is_current_fact": False})
