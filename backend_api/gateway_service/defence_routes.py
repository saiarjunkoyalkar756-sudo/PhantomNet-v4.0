"""Tenant-scoped API routes for Phase H Defence Readiness.

All telemetry stays separated by `data_origin` (`synthetic` vs `authorized_provider`),
and all response actions remain strictly simulated (`enforcement_enabled = False`).
"""

from __future__ import annotations

from collections import Counter
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.core.response import success_response
from backend_api.detection.service import (
    DETECTION_RULE_VERSION,
    create_finding_investigation_task,
    list_findings,
    run_detection_for_tenant,
)
from backend_api.iam_service.policy import require_capability
from backend_api.response_providers.service import (
    ResponseSimulateRequest,
    list_response_providers,
    list_response_simulations,
    record_response_simulation,
)
from backend_api.shared.database import User, get_db
from backend_api.telemetry.models import TELEMETRY_SCHEMA_VERSION, TelemetryIngestRequest
from backend_api.telemetry.registry import list_telemetry_providers
from backend_api.telemetry.service import ingest_telemetry_batch, list_telemetry_events

router = APIRouter(prefix="/api/platform/defence", tags=["Defence Readiness (Phase H)"])


def _tenant_uuid(user: User) -> UUID:
    return UUID(str(user.tenant_id))


def _actor(user: User) -> str:
    return str(getattr(user, "username", None) or getattr(user, "email", None) or "operator")


@router.get("/overview")
async def defence_overview(
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = _tenant_uuid(current_user)
    events, total_events = await list_telemetry_events(db, tenant_id=tid, limit=200, offset=0)
    findings, total_findings = await list_findings(db, tenant_id=tid, limit=200, offset=0)
    _, total_sims = await list_response_simulations(db, tenant_id=tid, limit=1, offset=0)
    tel_providers = list_telemetry_providers()
    resp_providers = list_response_providers()
    return success_response(
        data={
            "telemetry_schema_version": TELEMETRY_SCHEMA_VERSION,
            "detection_rule_version": DETECTION_RULE_VERSION,
            "total_telemetry_events": total_events,
            "events_by_origin": dict(Counter(e.data_origin for e in events)),
            "total_findings": total_findings,
            "findings_by_severity": dict(Counter(f["severity"] for f in findings)),
            "findings_by_status": dict(Counter(f["status"] for f in findings)),
            "total_response_simulations": total_sims,
            "telemetry_providers_configured": sum(1 for p in tel_providers if p.configured),
            "telemetry_providers_total": len(tel_providers),
            "response_providers_configured": sum(1 for p in resp_providers if p["configured"]),
            "response_providers_total": len(resp_providers),
            "enforcement_enabled": False,
        }
    )


@router.get("/telemetry/providers")
async def get_telemetry_providers(
    current_user: User = Depends(require_capability("alerts:read")),
):
    return success_response(data={"items": [p.model_dump() for p in list_telemetry_providers()]})


@router.post("/telemetry/ingest", status_code=status.HTTP_201_CREATED)
async def ingest_telemetry(
    body: TelemetryIngestRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    res = await ingest_telemetry_batch(
        db,
        tenant_id=_tenant_uuid(current_user),
        raw_events=body.events,
        actor=_actor(current_user),
    )
    return success_response(data=res)


@router.get("/telemetry/events")
async def get_telemetry_events(
    q: str = Query(default="", max_length=128),
    data_origin: str | None = Query(default=None, max_length=64),
    provider_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    items, total = await list_telemetry_events(
        db,
        tenant_id=_tenant_uuid(current_user),
        q=q,
        data_origin=data_origin,
        provider_id=provider_id,
        limit=limit,
        offset=offset,
    )
    return success_response(
        data={"items": [e.model_dump(mode="json") for e in items], "total": total, "limit": limit, "offset": offset}
    )


@router.post("/detection/evaluate")
async def evaluate_detections(
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    res = await run_detection_for_tenant(db, tenant_id=_tenant_uuid(current_user), actor=_actor(current_user))
    return success_response(data=res)


@router.get("/detection/findings")
async def get_detection_findings(
    severity: str | None = Query(default=None, max_length=32),
    status_filter: str | None = Query(default=None, alias="status", max_length=32),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    items, total = await list_findings(
        db,
        tenant_id=_tenant_uuid(current_user),
        severity=severity,
        status=status_filter,
        limit=limit,
        offset=offset,
    )
    return success_response(
        data={"rule_version": DETECTION_RULE_VERSION, "items": items, "total": total, "limit": limit, "offset": offset}
    )


@router.post("/detection/findings/{finding_id}/investigate", status_code=status.HTTP_201_CREATED)
async def investigate_finding(
    finding_id: str,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    try:
        res = await create_finding_investigation_task(
            db,
            tenant_id=_tenant_uuid(current_user),
            finding_id=finding_id,
            actor=_actor(current_user),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return success_response(data=res)


@router.get("/response/providers")
async def get_response_providers(
    current_user: User = Depends(require_capability("alerts:read")),
):
    return success_response(data={"items": list_response_providers(), "enforcement_enabled": False})


@router.post("/response/simulate", status_code=status.HTTP_201_CREATED)
async def simulate_response(
    body: ResponseSimulateRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    try:
        res = await record_response_simulation(
            db,
            tenant_id=_tenant_uuid(current_user),
            body=body,
            actor=_actor(current_user),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return success_response(data=res)


@router.get("/response/simulations")
async def get_response_simulations(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    items, total = await list_response_simulations(
        db, tenant_id=_tenant_uuid(current_user), limit=limit, offset=offset
    )
    return success_response(data={"items": items, "total": total, "limit": limit, "offset": offset})
