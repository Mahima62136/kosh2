from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.ingest import apply_document_parsed
from app.models import Holding, Income, ProfileOutbox, Transaction

ISIN_A = "INF000T00001"
ISIN_B = "INF000T00002"


def statement(owner="1", document_id=None, holdings=None, transactions=None, income=None) -> dict:
    document_id = document_id or str(uuid4())
    payload = {
        "document_id": document_id, "owner_id": owner, "kind": "cas",
        "holdings": holdings if holdings is not None else [
            {"fund_name": "Sample Bluechip Equity Fund - Direct Growth", "isin": ISIN_A,
             "units": "298.039", "current_nav": "52.0000", "avg_cost": "50.3290"},
            {"fund_name": "Sample Index Fund - Direct", "isin": ISIN_B,
             "units": "100.000", "current_nav": "26.0000", "avg_cost": "25.0000"},
        ],
        "transactions": transactions if transactions is not None else [
            {"holding_isin": ISIN_A, "occurred_on": "2026-01-05", "kind": "buy",
             "amount": "10000.00", "units": "200.000", "description": "Purchase"},
            {"holding_isin": ISIN_A, "occurred_on": "2026-02-05", "kind": "sip",
             "amount": "5000.00", "units": "98.039", "description": "SIP Purchase"},
        ],
        "income": income if income is not None else [],
    }
    return {
        "event_id": str(uuid4()), "event_type": "document.parsed", "schema_version": 1,
        "occurred_at": "2026-12-21T07:00:00+00:00", "producer": "ingestion-worker", "payload": payload,
    }


@pytest.fixture
def session(app):
    with app.state.session_factory() as s:
        yield s


def test_statement_lands_as_holdings_and_transactions(session):
    assert apply_document_parsed(session, statement()) is True
    holdings = session.scalars(select(Holding).where(Holding.owner_id == "1").order_by(Holding.isin)).all()
    assert [h.isin for h in holdings] == [ISIN_A, ISIN_B]
    assert holdings[0].units == Decimal("298.039") and holdings[0].avg_cost == Decimal("50.3290")
    transactions = session.scalars(select(Transaction).where(Transaction.owner_id == "1")).all()
    assert len(transactions) == 2
    assert all(t.holding_id == holdings[0].id for t in transactions)


def test_applying_the_same_event_twice_changes_nothing(session):
    event = statement()
    assert apply_document_parsed(session, event) is True
    assert apply_document_parsed(session, event) is False
    assert len(session.scalars(select(Transaction)).all()) == 2
    assert len(session.scalars(select(Holding)).all()) == 2


def test_the_same_document_under_a_new_event_id_does_not_duplicate_rows(session):
    document_id = str(uuid4())
    apply_document_parsed(session, statement(document_id=document_id))
    apply_document_parsed(session, statement(document_id=document_id))
    assert len(session.scalars(select(Transaction)).all()) == 2
    assert len(session.scalars(select(Holding)).all()) == 2


def test_a_profile_change_is_announced_with_the_source_document(session):
    document_id = str(uuid4())
    apply_document_parsed(session, statement(document_id=document_id, income=[
        {"financial_year": "2025-26", "kind": "salary", "amount": "120000.00"},
    ]))
    events = session.scalars(select(ProfileOutbox).where(ProfileOutbox.topic == "profile.updated")).all()
    payload = events[-1].body["payload"]
    assert payload == {"owner_id": "1", "changed": ["holdings", "transactions", "income"], "source_document_id": document_id}


def test_income_is_stored_by_financial_year(session):
    apply_document_parsed(session, statement(holdings=[], transactions=[], income=[
        {"financial_year": "2025-26", "kind": "salary", "amount": "120000.00"},
    ]))
    [row] = session.scalars(select(Income)).all()
    assert (row.financial_year, row.kind, row.amount) == ("2025-26", "salary", Decimal("120000.00"))


def test_one_advisors_statement_never_touches_another_advisors_rows(session):
    apply_document_parsed(session, statement(owner="1"))
    apply_document_parsed(session, statement(owner="2", holdings=[
        {"fund_name": "Sample Index Fund - Direct", "isin": ISIN_A, "units": "5.000",
         "current_nav": "26.0000", "avg_cost": "25.0000"},
    ], transactions=[]))
    owner_one = session.scalars(select(Holding).where(Holding.owner_id == "1", Holding.isin == ISIN_A)).one()
    owner_two = session.scalars(select(Holding).where(Holding.owner_id == "2", Holding.isin == ISIN_A)).one()
    assert owner_one.id != owner_two.id
    assert owner_one.units == Decimal("298.039")


def test_a_later_statement_updates_the_holding_rather_than_adding_one(session):
    apply_document_parsed(session, statement())
    apply_document_parsed(session, statement(holdings=[
        {"fund_name": "Sample Bluechip Equity Fund - Direct Growth", "isin": ISIN_A,
         "units": "310.000", "current_nav": "53.0000", "avg_cost": "50.3290"},
    ], transactions=[]))
    rows = session.scalars(select(Holding).where(Holding.owner_id == "1", Holding.isin == ISIN_A)).all()
    assert len(rows) == 1 and rows[0].units == Decimal("310.000")


def test_holding_without_a_purchase_record_is_skipped_with_its_transactions(session):
    apply_document_parsed(session, statement(holdings=[
        {"fund_name": "Transferred In Fund", "isin": ISIN_B, "units": "10.000", "current_nav": "30.0000"},
    ], transactions=[
        {"holding_isin": ISIN_B, "occurred_on": "2026-01-10", "kind": "buy", "amount": "100.00"},
    ]))
    assert session.scalars(select(Holding)).all() == []
    assert session.scalars(select(Transaction)).all() == []


def test_transaction_for_an_unknown_holding_is_skipped(session):
    apply_document_parsed(session, statement(holdings=[], transactions=[
        {"holding_isin": ISIN_A, "occurred_on": "2026-01-10", "kind": "buy", "amount": "100.00"},
    ]))
    assert session.scalars(select(Transaction)).all() == []


def test_unknown_fields_are_refused_and_nothing_is_written(session):
    event = statement()
    event["payload"]["pan"] = "ABCDE1234F"
    with pytest.raises(ValueError):
        apply_document_parsed(session, event)
    assert session.scalars(select(Holding)).all() == []


def test_wrong_event_type_is_refused(session):
    event = statement()
    event["event_type"] = "document.uploaded"
    with pytest.raises(ValueError):
        apply_document_parsed(session, event)


def test_bad_isin_is_refused(session):
    with pytest.raises(ValueError):
        apply_document_parsed(session, statement(holdings=[
            {"fund_name": "X", "isin": "not-an-isin", "units": "1", "avg_cost": "1"},
        ]))
