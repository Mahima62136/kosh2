"""Holdings, transactions, income and loans for the signed-in advisor. Every write publishes profile.updated
through the outbox, in the same transaction as the change."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from kosh_common.db import utcnow
from kosh_common.events import EventEnvelope
from kosh_common.logging_setup import mask_text
from kosh_common.outbox import enqueue

from app.deps import get_owner, get_session
from app.models import Holding, Income, Loan, ProfileOutbox, Transaction
from app.schemas import HoldingIn, IncomeIn, LoanIn, TransactionIn

router = APIRouter(prefix="/api/v1/profile", tags=["profile"])
PRODUCER = "profile-service"


def _publish(session: Session, owner_id: str, changed: str) -> None:
    """Records that this owner's profile changed. source_document_id is null for manual edits."""
    envelope = EventEnvelope(
        event_id=uuid4(), event_type="profile.updated", schema_version=1, occurred_at=utcnow(), producer=PRODUCER,
        payload={"owner_id": owner_id, "changed": [changed], "source_document_id": None},
    )
    enqueue(session, ProfileOutbox, envelope)


def _plain(value):
    """Money and dates go out as exact strings. A JSON number can silently lose precision."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _money(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01")))


def _as_dict(row) -> dict:
    return {c.name: _plain(getattr(row, c.name)) for c in row.__table__.columns if c.name != "owner_id"}


def _owned(session: Session, model, row_id: int, owner_id: str):
    row = session.scalar(select(model).where(model.id == row_id, model.owner_id == owner_id))
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    return row


# ---- holdings ----

@router.post("/holdings", status_code=status.HTTP_201_CREATED)
def add_holding(body: HoldingIn, owner: str = Depends(get_owner), session: Session = Depends(get_session)):
    row = Holding(owner_id=owner, fund_name=mask_text(body.fund_name), isin=body.isin, units=body.units,
                  avg_cost=body.avg_cost, current_nav=body.current_nav)
    session.add(row)
    session.flush()
    _publish(session, owner, "holdings")
    session.commit()
    return _as_dict(row)


@router.get("/holdings")
def list_holdings(owner: str = Depends(get_owner), session: Session = Depends(get_session)):
    rows = session.scalars(select(Holding).where(Holding.owner_id == owner).order_by(Holding.id)).all()
    return [_as_dict(r) for r in rows]


@router.delete("/holdings/{holding_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_holding(holding_id: int, owner: str = Depends(get_owner), session: Session = Depends(get_session)):
    session.delete(_owned(session, Holding, holding_id, owner))
    _publish(session, owner, "holdings")
    session.commit()


# ---- transactions ----

@router.post("/transactions", status_code=status.HTTP_201_CREATED)
def add_transaction(body: TransactionIn, owner: str = Depends(get_owner), session: Session = Depends(get_session)):
    if body.occurred_on > date.today():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "a transaction cannot be dated in the future")
    if body.holding_id is not None:
        _owned(session, Holding, body.holding_id, owner)  # refuses a holding that belongs to someone else
    row = Transaction(owner_id=owner, holding_id=body.holding_id, occurred_on=body.occurred_on, kind=body.kind,
                      amount=body.amount, units=body.units,
                      description=mask_text(body.description) if body.description else None)
    session.add(row)
    session.flush()
    _publish(session, owner, "transactions")
    session.commit()
    return _as_dict(row)


@router.get("/transactions")
def list_transactions(owner: str = Depends(get_owner), session: Session = Depends(get_session)):
    rows = session.scalars(select(Transaction).where(Transaction.owner_id == owner).order_by(Transaction.occurred_on)).all()
    return [_as_dict(r) for r in rows]


@router.delete("/transactions/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(transaction_id: int, owner: str = Depends(get_owner), session: Session = Depends(get_session)):
    session.delete(_owned(session, Transaction, transaction_id, owner))
    _publish(session, owner, "transactions")
    session.commit()


# ---- income ----

@router.post("/income", status_code=status.HTTP_201_CREATED)
def add_income(body: IncomeIn, owner: str = Depends(get_owner), session: Session = Depends(get_session)):
    row = Income(owner_id=owner, financial_year=body.financial_year, kind=body.kind, amount=body.amount)
    session.add(row)
    session.flush()
    _publish(session, owner, "income")
    session.commit()
    return _as_dict(row)


@router.get("/income")
def list_income(owner: str = Depends(get_owner), session: Session = Depends(get_session)):
    rows = session.scalars(select(Income).where(Income.owner_id == owner).order_by(Income.financial_year, Income.id)).all()
    return [_as_dict(r) for r in rows]


@router.delete("/income/{income_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_income(income_id: int, owner: str = Depends(get_owner), session: Session = Depends(get_session)):
    session.delete(_owned(session, Income, income_id, owner))
    _publish(session, owner, "income")
    session.commit()


# ---- loans ----

@router.post("/loans", status_code=status.HTTP_201_CREATED)
def add_loan(body: LoanIn, owner: str = Depends(get_owner), session: Session = Depends(get_session)):
    row = Loan(owner_id=owner, lender=mask_text(body.lender), principal=body.principal, annual_rate=body.annual_rate,
               tenure_months=body.tenure_months, outstanding=body.outstanding)
    session.add(row)
    session.flush()
    _publish(session, owner, "loans")
    session.commit()
    return _as_dict(row)


@router.get("/loans")
def list_loans(owner: str = Depends(get_owner), session: Session = Depends(get_session)):
    rows = session.scalars(select(Loan).where(Loan.owner_id == owner).order_by(Loan.id)).all()
    return [_as_dict(r) for r in rows]


@router.delete("/loans/{loan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_loan(loan_id: int, owner: str = Depends(get_owner), session: Session = Depends(get_session)):
    session.delete(_owned(session, Loan, loan_id, owner))
    _publish(session, owner, "loans")
    session.commit()


# ---- summary ----

@router.get("/summary")
def summary(owner: str = Depends(get_owner), session: Session = Depends(get_session)):
    holdings = session.scalars(select(Holding).where(Holding.owner_id == owner)).all()
    loans = session.scalars(select(Loan).where(Loan.owner_id == owner)).all()
    income = session.scalars(select(Income).where(Income.owner_id == owner)).all()
    by_year: dict[str, Decimal] = {}
    for i in income:
        by_year[i.financial_year] = by_year.get(i.financial_year, Decimal("0")) + i.amount
    holdings_value = sum((h.units * (h.current_nav if h.current_nav is not None else h.avg_cost) for h in holdings), Decimal("0"))
    loans_outstanding = sum((l.outstanding if l.outstanding is not None else l.principal for l in loans), Decimal("0"))
    return {
        "holdings_value": _money(holdings_value),
        "loans_outstanding": _money(loans_outstanding),
        "income_by_financial_year": {fy: _money(total) for fy, total in by_year.items()},
        "as_of": datetime.now(UTC).isoformat(),
    }
