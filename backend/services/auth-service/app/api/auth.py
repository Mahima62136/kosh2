from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from kosh_common.auth import Principal, Role

from app.audit import record
from app.db import as_utc, utcnow
from app.deps import get_principal, get_session
from app.models import RefreshToken, User
from app.security import hash_password, hash_refresh_token, issue_access_token, new_refresh_token, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=200)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class MeOut(BaseModel):
    user_id: str
    role: str


def _owner_of(user: User | None) -> int | None:
    """An advisor owns the audit events about their own account. Admins and unknown callers own none."""
    return user.id if user is not None and user.role == Role.ADVISOR.value else None


def _issue(request: Request, session: Session, user: User) -> TokenPair:
    settings = request.app.state.settings
    raw, digest = new_refresh_token()
    session.add(RefreshToken(user_id=user.id, token_hash=digest, expires_at=utcnow() + timedelta(days=settings.refresh_token_days)))
    access = issue_access_token(
        user.id, Role(user.role), request.app.state.private_key, settings.jwt_issuer, settings.jwt_audience, settings.access_token_minutes
    )
    return TokenPair(access_token=access, refresh_token=raw, expires_in=settings.access_token_minutes * 60)


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: Credentials, session: Session = Depends(get_session)) -> dict[str, str]:
    """Advisors sign up themselves. Admins are created by an existing admin, never here."""
    if session.scalar(select(User.id).where(User.email == body.email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "account already exists")
    user = User(email=body.email, password_hash=hash_password(body.password), role=Role.ADVISOR.value)
    session.add(user)
    session.flush()
    # The new advisor owns this event, so they can see their own account history.
    record(session, actor_id=user.id, actor_role=Role.ADVISOR.value, action="create", resource_type="user", resource_id=user.id,
           outcome="allowed", owner_id=user.id)
    session.commit()
    return {"user_id": str(user.id), "role": Role.ADVISOR.value}


@router.post("/login", response_model=TokenPair)
def login(request: Request, body: Credentials, session: Session = Depends(get_session)) -> TokenPair:
    user = session.scalar(select(User).where(User.email == body.email))
    password_ok = verify_password(body.password, user.password_hash if user else None)
    if not user or not user.is_active or not password_ok:
        # An unknown email has no role; it is recorded as "service" (an unauthenticated caller).
        # Advisor accounts own their login events. Unknown emails and admin accounts have no owner.
        record(session, actor_id=user.id if user else "anonymous", actor_role=user.role if user else "service", action="login",
               resource_type="session", resource_id="login", outcome="denied", owner_id=_owner_of(user))
        session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "email or password is wrong")
    pair = _issue(request, session, user)
    record(session, actor_id=user.id, actor_role=user.role, action="login", resource_type="session", resource_id=user.id,
           outcome="allowed", owner_id=_owner_of(user))
    session.commit()
    return pair


@router.post("/refresh", response_model=TokenPair)
def refresh(request: Request, body: RefreshIn, session: Session = Depends(get_session)) -> TokenPair:
    row = session.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(body.refresh_token)))
    if row is None or as_utc(row.expires_at) <= utcnow():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "refresh token invalid")
    if row.revoked_at is not None:
        # A used token was presented again: someone holds a copy. Revoke every session of that user.
        for other in session.scalars(select(RefreshToken).where(RefreshToken.user_id == row.user_id, RefreshToken.revoked_at.is_(None))):
            other.revoked_at = utcnow()
        session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "refresh token invalid")
    user = session.get(User, row.user_id)
    row.revoked_at = utcnow()
    if user is None or not user.is_active:
        session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "refresh token invalid")
    pair = _issue(request, session, user)
    session.commit()
    return pair


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(body: RefreshIn, session: Session = Depends(get_session)) -> Response:
    row = session.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(body.refresh_token)))
    if row is not None and row.revoked_at is None:
        row.revoked_at = utcnow()
        user = session.get(User, row.user_id)
        record(session, actor_id=row.user_id, actor_role=user.role, action="logout", resource_type="session",
               resource_id=row.user_id, outcome="allowed", owner_id=_owner_of(user))
        session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=MeOut)
def me(principal: Principal = Depends(get_principal)) -> MeOut:
    return MeOut(user_id=principal.user_id, role=principal.role.value)
