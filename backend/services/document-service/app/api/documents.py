"""Document routes. Personal files belong to their owner. Reference files are added by admins and read by everyone."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select

from kosh_common.auth import Principal, Role, TokenError, verify_token
from kosh_common.events import EventEnvelope
from kosh_common.outbox import enqueue

from app.files import ALLOWED_TYPES, clean_filename, extension_of, sha256_of, storage_key
from app.models import Document, DocumentOutbox

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])
SCOPES = ("user", "reference")


class DocumentOut(BaseModel):
    id: UUID
    owner_id: str
    scope: str
    filename: str
    content_type: str
    size_bytes: int
    sha256: str
    created_at: datetime


def get_principal(request: Request) -> Principal:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not signed in")
    settings = request.app.state.settings
    try:
        return verify_token(header[7:], settings.jwt_public_key, settings.jwt_issuer, settings.jwt_audience)
    except TokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token") from exc


def _out(doc: Document) -> DocumentOut:
    return DocumentOut(
        id=doc.id, owner_id=doc.owner_id, scope=doc.scope, filename=doc.filename,
        content_type=doc.content_type, size_bytes=doc.size_bytes, sha256=doc.sha256, created_at=doc.created_at,
    )


def _can_read(doc: Document, principal: Principal) -> bool:
    return doc.scope == "reference" or doc.owner_id == principal.user_id


def _can_delete(doc: Document, principal: Principal) -> bool:
    if doc.scope == "reference":
        return principal.role is Role.ADMIN
    return doc.owner_id == principal.user_id


def _find(request: Request, principal: Principal, document_id: UUID) -> Document:
    with request.app.state.session_factory() as session:
        doc = session.get(Document, document_id)
        if doc is None or not _can_read(doc, principal):
            # Same answer for "missing" and "not yours", so ids cannot be probed.
            raise HTTPException(status.HTTP_404_NOT_FOUND, "document not found")
        return _out(doc)


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload(
    request: Request,
    file: UploadFile = File(...),
    scope: str = Form("user"),
    principal: Principal = Depends(get_principal),
) -> DocumentOut:
    settings = request.app.state.settings
    if scope not in SCOPES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "scope must be 'user' or 'reference'")
    if scope == "reference" and principal.role is not Role.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "only admins add reference documents")

    filename = clean_filename(file.filename)
    ext = extension_of(filename)
    if ext not in ALLOWED_TYPES:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "this file type is not accepted")

    data = file.file.read(settings.max_upload_bytes + 1)
    if not data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "the file is empty")
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "the file is larger than the limit")

    digest = sha256_of(data)
    content_type = ALLOWED_TYPES[ext]
    session_factory = request.app.state.session_factory

    with session_factory() as session:
        existing = session.scalar(
            select(Document).where(
                Document.owner_id == principal.user_id, Document.scope == scope, Document.sha256 == digest
            )
        )
        if existing is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, f"already uploaded as {existing.id}")

    document_id = uuid4()
    key = storage_key(scope, principal.user_id, document_id, filename)
    try:
        request.app.state.storage.put(key, data, content_type)
    except Exception as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "file storage is unavailable") from exc

    doc = Document(
        id=document_id, owner_id=principal.user_id, scope=scope, filename=filename,
        content_type=content_type, size_bytes=len(data), sha256=digest, storage_key=key,
    )
    envelope = EventEnvelope(
        event_id=uuid4(),
        event_type="document.uploaded",
        schema_version=1,
        occurred_at=datetime.now(UTC),
        producer="document-service",
        payload={
            "document_id": str(document_id),
            "owner_id": principal.user_id,
            "scope": scope,
            "storage_key": key,
            "filename": filename,
            "content_type": content_type,
            "size_bytes": len(data),
            "sha256": digest,
        },
    )
    try:
        with session_factory() as session:
            session.add(doc)
            enqueue(session, DocumentOutbox, envelope)
            session.commit()
    except Exception:
        # The row did not save, so the stored object would be an orphan. Remove it.
        request.app.state.storage.delete(key)
        raise
    return _out(doc)


@router.get("", response_model=list[DocumentOut])
def list_documents(
    request: Request,
    scope: str = Query("user", pattern="^(user|reference)$"),
    limit: int = Query(50, ge=1, le=200),
    principal: Principal = Depends(get_principal),
) -> list[DocumentOut]:
    with request.app.state.session_factory() as session:
        query = select(Document).where(Document.scope == scope)
        if scope == "user":
            query = query.where(Document.owner_id == principal.user_id)
        rows = session.scalars(query.order_by(Document.created_at.desc()).limit(limit)).all()
        return [_out(row) for row in rows]


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: UUID, request: Request, principal: Principal = Depends(get_principal)) -> DocumentOut:
    return _find(request, principal, document_id)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: UUID, request: Request, principal: Principal = Depends(get_principal)) -> None:
    with request.app.state.session_factory() as session:
        doc = session.get(Document, document_id)
        if doc is None or not _can_read(doc, principal):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "document not found")
        if not _can_delete(doc, principal):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "you cannot delete this document")
        key = doc.storage_key
        session.delete(doc)
        session.commit()
    request.app.state.storage.delete(key)
