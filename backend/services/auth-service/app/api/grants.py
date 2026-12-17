"""Admin access to an advisor's data. The advisor approves; the grant expires within the limit set in settings."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from kosh_common.auth import Principal

from app.audit import record
from app.db import as_utc, utcnow
from app.deps import get_session, require
from app.models import AccessGrant, User

router = APIRouter(prefix="/api/v1/grants", tags=["grants"])


class GrantRequestIn(BaseModel):
    owner_id: int = Field(gt=0)
    reason: str = Field(min_length=5, max_length=300)
    days: int = Field(ge=1)


class GrantOut(BaseModel):
    id: int
    admin_id: int
    owner_id: int
    reason: str
    requested_days: int
    status: str
    created_at: str
    expires_at: str | None


def _out(g: AccessGrant) -> GrantOut:
    return GrantOut(
        id=g.id, admin_id=g.admin_id, owner_id=g.owner_id, reason=g.reason, requested_days=g.requested_days,
        status=g.status, created_at=g.created_at.isoformat(), expires_at=g.expires_at.isoformat() if g.expires_at else None,
    )


def _own_grant(session: Session, grant_id: int, principal: Principal) -> AccessGrant:
    """Only the advisor the grant is about can see or decide it. Anyone else gets 404, not 403, so ids are not revealed."""
    grant = session.get(AccessGrant, grant_id)
    if grant is None or grant.owner_id != int(principal.user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "grant not found")
    return grant


@router.post("", status_code=status.HTTP_201_CREATED, response_model=GrantOut)
def request_grant(request: Request, body: GrantRequestIn, principal: Principal = Depends(require("grant_requests", "create")),
                  session: Session = Depends(get_session)) -> GrantOut:
    if body.days > request.app.state.settings.grant_max_days:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"at most {request.app.state.settings.grant_max_days} days")
    owner = session.get(User, body.owner_id)
    if owner is None or owner.role != "advisor" or not owner.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "advisor not found")
    grant = AccessGrant(admin_id=int(principal.user_id), owner_id=owner.id, reason=body.reason, requested_days=body.days, status="requested")
    session.add(grant)
    session.flush()
    # The reason stays in access_grants. It is free text, so it is not copied into the audit log.
    record(session, actor_id=principal.user_id, actor_role=principal.role.value, action="grant", resource_type="access_grant",
           resource_id=grant.id, owner_id=owner.id, outcome="allowed")
    session.commit()
    return _out(grant)


@router.get("/outgoing", response_model=list[GrantOut])
def my_requests(principal: Principal = Depends(require("grant_requests", "read")), session: Session = Depends(get_session)) -> list[GrantOut]:
    rows = session.scalars(select(AccessGrant).where(AccessGrant.admin_id == int(principal.user_id)).order_by(AccessGrant.id))
    return [_out(g) for g in rows]


@router.get("/incoming", response_model=list[GrantOut])
def pending_for_me(principal: Principal = Depends(require("grant_decisions", "read")), session: Session = Depends(get_session)) -> list[GrantOut]:
    rows = session.scalars(select(AccessGrant).where(AccessGrant.owner_id == int(principal.user_id), AccessGrant.status == "requested").order_by(AccessGrant.id))
    return [_out(g) for g in rows]


@router.post("/{grant_id}/approve", response_model=GrantOut)
def approve(grant_id: int, principal: Principal = Depends(require("grant_decisions", "decide")), session: Session = Depends(get_session)) -> GrantOut:
    grant = _own_grant(session, grant_id, principal)
    if grant.status != "requested":
        raise HTTPException(status.HTTP_409_CONFLICT, f"grant is {grant.status}")
    now = utcnow()
    grant.status = "approved"
    grant.decided_at = now
    grant.expires_at = now + timedelta(days=grant.requested_days)
    record(session, actor_id=principal.user_id, actor_role=principal.role.value, action="grant", resource_type="access_grant",
           resource_id=grant.id, owner_id=grant.owner_id, outcome="allowed")
    session.commit()
    return _out(grant)


@router.post("/{grant_id}/reject", response_model=GrantOut)
def reject(grant_id: int, principal: Principal = Depends(require("grant_decisions", "decide")), session: Session = Depends(get_session)) -> GrantOut:
    grant = _own_grant(session, grant_id, principal)
    if grant.status != "requested":
        raise HTTPException(status.HTTP_409_CONFLICT, f"grant is {grant.status}")
    grant.status = "rejected"
    grant.decided_at = utcnow()
    record(session, actor_id=principal.user_id, actor_role=principal.role.value, action="grant", resource_type="access_grant",
           resource_id=grant.id, owner_id=grant.owner_id, outcome="denied")
    session.commit()
    return _out(grant)


@router.post("/{grant_id}/revoke", response_model=GrantOut)
def revoke(grant_id: int, principal: Principal = Depends(require("grant_decisions", "decide")), session: Session = Depends(get_session)) -> GrantOut:
    grant = _own_grant(session, grant_id, principal)
    if grant.status != "approved":
        raise HTTPException(status.HTTP_409_CONFLICT, f"grant is {grant.status}")
    grant.status = "revoked"
    record(session, actor_id=principal.user_id, actor_role=principal.role.value, action="revoke", resource_type="access_grant",
           resource_id=grant.id, owner_id=grant.owner_id, outcome="allowed")
    session.commit()
    return _out(grant)
