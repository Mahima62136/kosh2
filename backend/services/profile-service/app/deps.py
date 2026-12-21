from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from kosh_common.auth import Principal, Role, TokenError, verify_token

_bearer = HTTPBearer(auto_error=False)


def get_session(request: Request):
    with request.app.state.session_factory() as session:
        yield session


def get_principal(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Principal:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not signed in")
    settings = request.app.state.settings
    try:
        return verify_token(credentials.credentials, settings.jwt_public_key, settings.jwt_issuer, settings.jwt_audience)
    except TokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token") from exc


def get_owner(principal: Principal = Depends(get_principal)) -> str:
    """Profile data belongs to advisors. Admins reach a client's data only through an approved grant (not built yet),
    so they are refused here rather than shown everything."""
    if principal.role != Role.ADVISOR:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "profile data is available to the owning advisor only")
    return principal.user_id
