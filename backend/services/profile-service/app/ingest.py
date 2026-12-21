"""Applies document.parsed to the owner's profile: statement holdings, investment transactions and income.

Idempotency: each applied event id is recorded in processed_events in the same transaction, so a redelivered event
is skipped. Holdings match on (owner, ISIN). Transactions and income match on (owner, source document, their own
fields), so a document parsed again under a new event id does not duplicate rows.

Known limits:
- A holding with no purchase record has no average cost, so it is skipped with its transactions. Counted, not stored.
- A later statement overwrites a holding's units and NAV with its own figures. Statements carry no as-of date yet,
  so an older statement that arrives later will overwrite a newer one."""

from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from kosh_common.db import utcnow
from kosh_common.events import EventEnvelope
from kosh_common.outbox import enqueue

from app.models import Holding, Income, ProcessedEvent, ProfileOutbox, Transaction

EVENT = "document.parsed"
PRODUCER = "profile-service"
ISIN = r"^[A-Z0-9]{12}$"


class ParsedHolding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    isin: str = Field(pattern=ISIN)
    fund_name: str = Field(min_length=1, max_length=200)
    units: Decimal = Field(gt=0)
    current_nav: Decimal | None = Field(default=None, gt=0)
    avg_cost: Decimal | None = Field(default=None, gt=0)


class ParsedTransaction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    holding_isin: str = Field(pattern=ISIN)
    occurred_on: date
    kind: Literal["buy", "sell", "sip", "dividend", "redemption"]
    amount: Decimal = Field(ge=0)
    units: Decimal | None = Field(default=None, ge=0)
    description: str | None = Field(default=None, max_length=200)


class ParsedIncome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    financial_year: str = Field(pattern=r"^\d{4}-\d{2}$")
    kind: Literal["salary", "interest", "dividend", "rent", "other"]
    amount: Decimal = Field(ge=0)


class DocumentParsed(BaseModel):
    """Mirrors the document.parsed payload built by ingestion-worker. Unknown fields are refused."""

    model_config = ConfigDict(extra="forbid")

    document_id: UUID
    owner_id: str = Field(min_length=1, max_length=64)
    kind: Literal["cas", "bank"]
    holdings: list[ParsedHolding] = Field(default_factory=list)
    transactions: list[ParsedTransaction] = Field(default_factory=list)
    income: list[ParsedIncome] = Field(default_factory=list)


def apply_document_parsed(session: Session, envelope_raw: dict) -> bool:
    """Returns True when the event was applied and False when it was already applied.
    Raises ValueError for input that cannot be applied; nothing is written in that case."""
    envelope = EventEnvelope.model_validate(envelope_raw)
    if envelope.event_type != EVENT:
        raise ValueError(f"not a {EVENT} event: {envelope.event_type}")
    event_id = str(envelope.event_id)
    if session.get(ProcessedEvent, event_id) is not None:
        return False

    data = DocumentParsed.model_validate(envelope.payload)
    source = str(data.document_id)
    owner = data.owner_id

    holding_ids: dict[str, int] = {}
    for item in data.holdings:
        if item.avg_cost is None:
            continue  # no purchase record, so no average cost: see the module note
        holding = session.scalar(select(Holding).where(Holding.owner_id == owner, Holding.isin == item.isin))
        if holding is None:
            holding = Holding(
                owner_id=owner, isin=item.isin, fund_name=item.fund_name, units=item.units,
                avg_cost=item.avg_cost, current_nav=item.current_nav, source_document_id=source,
            )
            session.add(holding)
            session.flush()
        else:
            holding.fund_name = item.fund_name
            holding.units = item.units
            holding.avg_cost = item.avg_cost
            holding.current_nav = item.current_nav
            holding.source_document_id = source
        holding_ids[item.isin] = holding.id

    for item in data.transactions:
        holding_id = holding_ids.get(item.holding_isin)
        if holding_id is None:
            continue
        duplicate = session.scalar(select(Transaction.id).where(
            Transaction.owner_id == owner, Transaction.source_document_id == source,
            Transaction.holding_id == holding_id, Transaction.occurred_on == item.occurred_on,
            Transaction.kind == item.kind, Transaction.amount == item.amount,
        ))
        if duplicate is None:
            session.add(Transaction(
                owner_id=owner, holding_id=holding_id, occurred_on=item.occurred_on, kind=item.kind,
                amount=item.amount, units=item.units, description=item.description, source_document_id=source,
            ))

    for item in data.income:
        duplicate = session.scalar(select(Income.id).where(
            Income.owner_id == owner, Income.source_document_id == source,
            Income.financial_year == item.financial_year, Income.kind == item.kind, Income.amount == item.amount,
        ))
        if duplicate is None:
            session.add(Income(
                owner_id=owner, financial_year=item.financial_year, kind=item.kind,
                amount=item.amount, source_document_id=source,
            ))

    session.add(ProcessedEvent(event_id=event_id, processed_at=utcnow()))
    changed = [name for name, rows in (
        ("holdings", data.holdings), ("transactions", data.transactions), ("income", data.income),
    ) if rows]
    if changed:
        enqueue(session, ProfileOutbox, EventEnvelope(
            event_id=uuid4(), event_type="profile.updated", schema_version=1, occurred_at=utcnow(), producer=PRODUCER,
            payload={"owner_id": owner, "changed": changed, "source_document_id": source},
        ))
    session.commit()
    return True
