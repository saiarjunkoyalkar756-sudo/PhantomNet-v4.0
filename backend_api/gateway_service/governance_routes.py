"""Tenant-scoped Decision Governance API routes (Phase E — simulation only)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend_api.core.response import success_response
from backend_api.governance.models import (
    DecisionConflictError,
    DecisionCreateRequest,
    DecisionReviewRequest,
    InvalidDecisionTransitionError,
    SelfApprovalForbiddenError,
)
from backend_api.governance.policy import POLICIES, POLICY_VERSION
from backend_api.governance.store import (
    create_decision,
    evaluate_decision,
    get_decision,
    get_governance_overview,
    list_decisions,
    review_decision,
    simulate_decision,
)
from backend_api.iam_service.policy import require_capability
from backend_api.shared.database import User, get_db

router = APIRouter(prefix="/api/platform/decisions", tags=["Decision Governance (Simulation Only)"])


def _tenant_uuid(user: User) -> UUID:
    return UUID(str(user.tenant_id))


def _actor_name(user: User) -> str:
    return str(getattr(user, "username", None) or getattr(user, "email", None) or "operator")


@router.get("/overview")
async def governance_overview(
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    data = await get_governance_overview(db, tenant_id=_tenant_uuid(current_user))
    return success_response(data=data)


@router.get("/policies")
async def list_policies(
    current_user: User = Depends(require_capability("alerts:read")),
):
    return success_response(data={"policy_version": POLICY_VERSION, "items": POLICIES})


@router.get("/simulations")
async def list_simulations(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    items, _ = await list_decisions(db, tenant_id=_tenant_uuid(current_user), limit=200, offset=0)
    sims = [
        {
            "decision_id": i["decision_id"],
            "title": i["title"],
            "category": i["category"],
            "status": i["status"],
            "is_simulated": True,
            "simulation": i["simulation"],
            "evidence_refs": i["evidence_refs"],
            "updated_at": i["updated_at"],
        }
        for i in items
        if i.get("simulation") is not None
    ]
    total = len(sims)
    return success_response(
        data={"items": sims[offset : offset + limit], "total": total, "limit": limit, "offset": offset}
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def propose_decision(
    body: DecisionCreateRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    item = await create_decision(
        db,
        tenant_id=_tenant_uuid(current_user),
        body=body,
        actor=_actor_name(current_user),
    )
    return success_response(data=item)


@router.get("")
async def get_decisions(
    q: str = Query(default="", max_length=256),
    status_filter: str | None = Query(default=None, alias="status", max_length=64),
    category: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    items, total = await list_decisions(
        db,
        tenant_id=_tenant_uuid(current_user),
        q=q,
        status=status_filter,
        category=category,
        limit=limit,
        offset=offset,
    )
    return success_response(data={"items": items, "total": total, "limit": limit, "offset": offset})


@router.get("/{decision_id}")
async def get_decision_detail(
    decision_id: str,
    current_user: User = Depends(require_capability("alerts:read")),
    db: AsyncSession = Depends(get_db),
):
    try:
        item = await get_decision(db, tenant_id=_tenant_uuid(current_user), decision_id=decision_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return success_response(data=item)


@router.post("/{decision_id}/evaluate")
async def run_policy_evaluation(
    decision_id: str,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    try:
        item = await evaluate_decision(
            db,
            tenant_id=_tenant_uuid(current_user),
            decision_id=decision_id,
            actor=_actor_name(current_user),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidDecisionTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return success_response(data=item)


async def _handle_review(
    decision_id: str,
    action: str,
    body: DecisionReviewRequest,
    current_user: User,
    db: AsyncSession,
):
    try:
        item = await review_decision(
            db,
            tenant_id=_tenant_uuid(current_user),
            decision_id=decision_id,
            action=action,
            actor=_actor_name(current_user),
            comment=body.comment,
            expected_version=body.expected_version,
            actor_is_agent=bool(getattr(current_user, "is_agent", False)),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SelfApprovalForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (InvalidDecisionTransitionError, DecisionConflictError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return success_response(data=item)


@router.post("/{decision_id}/approve")
async def approve_decision(
    decision_id: str,
    body: DecisionReviewRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    return await _handle_review(decision_id, "approve", body, current_user, db)


@router.post("/{decision_id}/reject")
async def reject_decision(
    decision_id: str,
    body: DecisionReviewRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    return await _handle_review(decision_id, "reject", body, current_user, db)


@router.post("/{decision_id}/clarify")
async def clarify_decision(
    decision_id: str,
    body: DecisionReviewRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    return await _handle_review(decision_id, "clarify", body, current_user, db)


@router.post("/{decision_id}/cancel")
async def cancel_decision(
    decision_id: str,
    body: DecisionReviewRequest,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    return await _handle_review(decision_id, "cancel", body, current_user, db)


@router.post("/{decision_id}/simulate")
async def trigger_simulation(
    decision_id: str,
    current_user: User = Depends(require_capability("cases:write")),
    db: AsyncSession = Depends(get_db),
):
    try:
        item = await simulate_decision(
            db,
            tenant_id=_tenant_uuid(current_user),
            decision_id=decision_id,
            actor=_actor_name(current_user),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidDecisionTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return success_response(data=item)
