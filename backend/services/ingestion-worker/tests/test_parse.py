from decimal import Decimal

from app.parse import financial_year, parse_statement

CAS = """Consolidated Account Statement (sample)
Investor: Test Investor One        PAN: ABCDE1234F
Email: test.investor@example.com   Mobile: 9000000001

Folio 1001 | Sample Bluechip Equity Fund - Direct Growth | ISIN INF000T00001
Date         Transaction                         Amount       NAV        Units
2026-01-05   Purchase                        10000.00    50.0000    200.000
2026-02-05   SIP Purchase                     5000.00    51.0000     98.039
              Closing units 298.039  NAV 52.0000  Value 15498.03

Folio 1002 | Sample Index Fund - Direct | ISIN INF000T00002
Date         Transaction                         Amount       NAV        Units
2026-01-10   Purchase                         2500.00    25.0000    100.000
              Closing units 100.000  NAV 26.0000  Value 2600.00
"""

BANK_PDF = """SYNTHETIC TEST DATA - NOT A REAL STATEMENT
Account Statement (sample) - Sample Bank Ltd
Account holder: Test Investor One   Account: 123456789012   IFSC: TEST0000001
Period: 01-Jan-2026 to 31-Jan-2026
Date Description Debit Credit Balance
2026-01-01 SALARY CREDIT ACME TEST PVT LTD 120000.00 125000.00
2026-01-05 SIP DEBIT SAMPLE INDEX FUND 5000.00 120000.00
2026-01-12 UPI/P2M/0001/test@samplebank/GROCERY 1450.75 118549.25
2026-01-20 NEFT CR SAMPLE REFUND 850.00 119399.25
2026-01-28 ATM WDL SAMPLE BRANCH 2000.00 117399.25
"""


def test_cas_becomes_two_holdings_and_three_transactions():
    records = parse_statement(CAS)
    assert records.kind == "cas"
    assert [h["isin"] for h in records.holdings] == ["INF000T00001", "INF000T00002"]
    first = records.holdings[0]
    assert first["units"] == "298.039" and first["current_nav"] == "52.0000"
    assert first["avg_cost"] == "50.3290"  # 15000 over 298.039 units
    assert len(records.transactions) == 3
    assert {t["kind"] for t in records.transactions} == {"buy", "sip"}


def test_cas_masks_personal_values_in_descriptions_and_names():
    text = CAS.replace("Sample Index Fund", "Index PAN ABCDE1234F Fund")
    records = parse_statement(text)
    assert "ABCDE1234F" not in str(records.to_payload())


def test_bank_pdf_income_comes_from_balance_continuity():
    records = parse_statement(BANK_PDF)
    assert records.kind == "bank"
    assert records.income == [{"financial_year": "2025-26", "kind": "salary", "amount": "120000.00"}]
    assert records.transactions == [] and records.holdings == []


def test_bank_pdf_rows_that_do_not_reconcile_are_counted_not_guessed():
    broken = BANK_PDF.replace("120000.00 125000.00", "120000.00 999999.00")
    records = parse_statement(broken)
    assert records.income == []
    assert records.skipped_lines >= 1


def test_unknown_layout_returns_none():
    assert parse_statement("Just a letter about nothing in particular") is None


def test_financial_year_runs_april_to_march():
    from datetime import date

    assert financial_year(date(2026, 3, 31)) == "2025-26"
    assert financial_year(date(2026, 4, 1)) == "2026-27"
    assert financial_year(date(2026, 12, 21)) == "2026-27"


def test_money_values_are_strings_not_floats():
    records = parse_statement(CAS)
    for transaction in records.transactions:
        assert isinstance(transaction["amount"], str)
        assert isinstance(Decimal(transaction["amount"]), Decimal)
