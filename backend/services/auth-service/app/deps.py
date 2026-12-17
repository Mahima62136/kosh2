"""Request dependencies: who is calling (from a verified token) and whether the role may do this action."""

from collections.abc import Callable, Iterator

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from kosh_common.auth import Principal, TokenError, verify_token

_bearer = HTTPBearer(auto_error=False)


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


def get_principal(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Principal:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not signed in")
    state = request.app.state
    try:
        return verify_token(credentials.credentials, state.public_key, state.settings.jwt_issuer, state.settings.jwt_audience)
    except TokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token") from exc


def require(resource: str, action: str) -> Callable[..., Principal]:
    def check(request: Request, principal: Principal = Depends(get_principal)) -> Principal:
        if not request.app.state.authorizer.allowed(principal.role.value, resource, action):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "not allowed")
        return principal

    return check
