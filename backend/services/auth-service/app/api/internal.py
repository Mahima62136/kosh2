"""Routes for other services and for Traefik. Traefik does not publish /internal/ to the outside."""

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from kosh_common.auth import TokenError, verify_token

from app.db import as_utc, utcnow
from app.deps import _bearer, get_session
from app.models import AccessGrant

router = APIRouter(prefix="/internal/v1", include_in_schema=False)


@router.get("/grants/check")
def check_grant(admin_id: int, owner_id: int, session: Session = Depends(get_session)) -> dict[str, bool]:
    """True only if the advisor approved this admin and the grant has not expired or been revoked."""
    now = utcnow()
    grants = session.scalars(select(AccessGrant).where(AccessGrant.admin_id == admin_id, AccessGrant.owner_id == owner_id, AccessGrant.status == "approved"))
    return {"allowed": any(g.expires_at is not None and as_utc(g.expires_at) > now for g in grants)}


@router.get("/forward-auth")
def forward_auth(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Response:
    """Traefik ForwardAuth: 200 lets the request through and copies the user id and role to the service."""
    state = request.app.state
    if credentials is None:
        return Response(status_code=status.HTTP_401_UNAUTHORIZED)
    try:
        principal = verify_token(credentials.credentials, state.public_key, state.settings.jwt_issuer, state.settings.jwt_audience)
    except TokenError:
        return Response(status_code=status.HTTP_401_UNAUTHORIZED)
    return Response(status_code=status.HTTP_200_OK, headers={"X-User-Id": principal.user_id, "X-User-Role": principal.role.value})
