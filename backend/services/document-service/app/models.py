"""Documents this service stores, and the outbox that carries their events."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from kosh_common.db import utcnow
from kosh_common.outbox import OutboxMixin

from app.db import Base


class Document(Base):
    __tablename__ = "documents"
    # One copy of a file per owner and scope. Re-uploading the same bytes is a conflict, not a second copy.
    __table_args__ = (UniqueConstraint("owner_id", "scope", "sha256", name="uq_document_owner_scope_sha"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[str] = mapped_column(String(64), index=True)
    scope: Mapped[str] = mapped_column(String(16))  # "user" or "reference", as in the contract
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(300), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DocumentOutbox(OutboxMixin, Base):
    __tablename__ = "outbox"
