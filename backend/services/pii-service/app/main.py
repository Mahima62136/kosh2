"""PII service: finds and masks personal identifiers before text reaches a language model or a store.
Internal API only, never routed by the gateway.

The service keeps nothing and logs no text: a request's text and the values found in it exist only for
the length of the request. Logs record counts by type."""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import HTTPException
from kosh_common.app import create_app
from pydantic import BaseModel, Field

from app.config import Settings
from app.detect import TYPES, detect, mask

log = logging.getLogger("pii")
MAX_TOTAL_CHARS = 4_000_000


class MaskIn(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=2000)
    # token: [PAN_1], for text sent to a model. partial: XXXXXX234F, for text that is stored.
    style: Literal["token", "partial"] = "token"


class DetectIn(BaseModel):
    text: str = Field(max_length=200_000)


def _check_size(texts: list[str]) -> None:
    if sum(len(t) for t in texts) > MAX_TOTAL_CHARS:
        raise HTTPException(413, f"At most {MAX_TOTAL_CHARS:,} characters per request")


app = create_app(Settings())


@app.get("/internal/v1/types", tags=["pii"])
def types() -> dict[str, list[str]]:
    return {"types": list(TYPES)}


@app.post("/internal/v1/mask", tags=["pii"])
def mask_texts(body: MaskIn) -> dict:
    """Masked texts in the order given. `entities` holds, per text, the type, the replacement and the
    span in the original text. The values themselves are never returned: the caller already has them."""
    _check_size(body.texts)
    masked = mask(body.texts, body.style)
    if masked.counts:
        log.info("masked %s", masked.counts)
    return {"texts": masked.texts, "entities": masked.entities, "counts": masked.counts}


@app.post("/internal/v1/detect", tags=["pii"])
def detect_text(body: DetectIn) -> dict:
    """Where identifiers are, without changing the text. Used to check that a text is clean."""
    found = detect(body.text)
    return {
        "entities": [{"type": e.type, "start": e.start, "end": e.end} for e in found],
        "clean": not found,
    }
