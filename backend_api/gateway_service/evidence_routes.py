"""Tenant-scoped API routes for the Unified Evidence Explorer (Phase D).

Static routes (`/overview`, `/search`, `/timeline`, `/graph`) are registered
before dynamic `/{evidence_id}` routes so FastAPI never shadows them.
"""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.core.response import success_response
from backend_api.evidence_explorer.service import (
    EVIDENCE_TYPES,
    get_evidence_detail,
    get_evidence_graph,
    get_evidence_overview,
    search_evidence,
)
from backend_api.iam_service.policy import require_capability
from backend_api.shared.database import User, get_db

router = APIRouter(prefix="/api/platform/evidence", tags=["Evidence Explorer"])


def _tenant_uuid(user: User) -> UUID:
    return UUID(str(user.tenant_id))


@router.get("/overview")
async def evidence_overview(
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    data = await get_evidence_overview(db, tenant_id=_tenant_uuid(current_user))
    return success_response(data=data)


@router.get("/search")
async def evidence_search(
    q: str = Query(default="", max_length=256),
    evidence_type: str | None = Query(default=None, max_length=64),
    is_synthetic: bool | None = Query(default=None),
    start_time: str | None = Query(default=None, max_length=64),
    end_time: str | None = Query(default=None, max_length=64),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    if evidence_type and evidence_type not in EVIDENCE_TYPES:
        raise HTTPException(status_code=422, detail=f"Unsupported evidence_type '{evidence_type}'.")
    items, total = await search_evidence(
        db,
        tenant_id=_tenant_uuid(current_user),
        q=q,
        evidence_type=evidence_type,
        is_synthetic=is_synthetic,
        start_time=start_time,
        end_time=end_time,
        sort_dir=sort_dir,
        limit=limit,
        offset=offset,
    )
    return success_response(data={"items": items, "total": total, "limit": limit, "offset": offset})


@router.get("/timeline")
async def evidence_timeline(
    evidence_type: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    if evidence_type and evidence_type not in EVIDENCE_TYPES:
        raise HTTPException(status_code=422, detail=f"Unsupported evidence_type '{evidence_type}'.")
    items, total = await search_evidence(
        db,
        tenant_id=_tenant_uuid(current_user),
        evidence_type=evidence_type,
        sort_dir="desc",
        limit=limit,
        offset=offset,
    )
    return success_response(data={"items": items, "total": total, "limit": limit, "offset": offset})


@router.get("/graph")
async def evidence_graph(
    focus_id: str | None = Query(default=None, max_length=256),
    limit: int = Query(default=80, ge=1, le=200),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    graph = await get_evidence_graph(
        db,
        tenant_id=_tenant_uuid(current_user),
        focus_id=focus_id,
        limit=limit,
    )
    return success_response(data=graph)


@router.get("/{evidence_id}/related")
async def evidence_related(
    evidence_id: str,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    detail = await get_evidence_detail(db, tenant_id=_tenant_uuid(current_user), evidence_id=evidence_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Evidence record not found.")
    return success_response(data={"evidence_id": evidence_id, "related_items": detail["related_items"]})


@router.get("/{evidence_id}/provenance")
async def evidence_provenance(
    evidence_id: str,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    detail = await get_evidence_detail(db, tenant_id=_tenant_uuid(current_user), evidence_id=evidence_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Evidence record not found.")
    item = detail["item"]
    return success_response(
        data={
            "evidence_id": item["evidence_id"],
            "evidence_type": item["evidence_type"],
            "source_ref": item["source_ref"],
            "provenance": item["provenance"],
            "integrity_hash": item["integrity_hash"],
            "is_synthetic": item["is_synthetic"],
            "timestamp": item["timestamp"],
            "related_refs": item["related_refs"],
        }
    )


@router.get("/{evidence_id}")
async def evidence_detail(
    evidence_id: str,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    detail = await get_evidence_detail(db, tenant_id=_tenant_uuid(current_user), evidence_id=evidence_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Evidence record not found.")
    return success_response(data=detail)
