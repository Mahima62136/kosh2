"""Query the audit log. Admins see everything. Advisors see only events about their own data."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from kosh_common.auth import Principal, TokenError, verify_token

from app.models import AuditEvent

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])


class AuditEventOut(BaseModel):
    event_id: str
    event_type: str
    occurred_at: str
    producer: str
    actor_id: str
    actor_role: str
    action: str
    resource_type: str
    resource_id: str
    owner_id: str | None
    outcome: str
    reason: str | None
    agent: str | None


def get_principal(request: Request) -> Principal:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not signed in")
    settings = request.app.state.settings
    try:
        return verify_token(header[7:], settings.jwt_public_key, settings.jwt_issuer, settings.jwt_audience)
    except TokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token") from exc


@router.get("/events", response_model=list[AuditEventOut])
def list_events(
    request: Request,
    owner_id: str | None = Query(default=None, max_length=64),
    actor_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(get_principal),
) -> list[AuditEventOut]:
    if principal.role.value == "advisor":
        if owner_id is not None and owner_id != principal.user_id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "advisors see only their own events")
        owner_id = principal.user_id
    elif principal.role.value != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "not allowed")

    query = select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)
    if owner_id is not None:
        query = query.where(AuditEvent.owner_id == owner_id)
    if actor_id is not None:
        query = query.where(AuditEvent.actor_id == actor_id)
    session: Session = request.app.state.session_factory()
    with session:
        rows = session.scalars(query).all()
        return [
            AuditEventOut(
                event_id=str(r.event_id), event_type=r.event_type, occurred_at=r.occurred_at.isoformat(), producer=r.producer,
                actor_id=r.actor_id, actor_role=r.actor_role, action=r.action, resource_type=r.resource_type,
                resource_id=r.resource_id, owner_id=r.owner_id, outcome=r.outcome, reason=r.reason, agent=r.agent,
            )
            for r in rows
        ]
