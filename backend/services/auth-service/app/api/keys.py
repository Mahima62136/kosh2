import json

from fastapi import APIRouter, Request
from jwt.algorithms import RSAAlgorithm

router = APIRouter(tags=["keys"])


@router.get("/.well-known/jwks.json")
def jwks(request: Request) -> dict[str, list[dict]]:
    """Public key that every service uses to check tokens. It holds no secret."""
    state = request.app.state
    jwk = json.loads(RSAAlgorithm.to_jwk(state.public_key_obj))
    jwk.update({"kid": state.key_id, "use": "sig", "alg": "RS256"})
    return {"keys": [jwk]}
