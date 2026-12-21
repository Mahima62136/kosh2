"""Turns the generic CAS and bank layouts into typed records. Any other layout gives no records.

These patterns match the synthetic samples in sample-statements/. Real CAS and bank layouts differ, so
expect to adjust them once real statements are available. Money stays Decimal until the payload is built,
and leaves as strings, so no float rounding can creep in. Bank debits are read but not stored: profile-service
keeps investment transactions and income only."""

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from kosh_common.logging_setup import mask_text

NUM = r"[\d,]+(?:\.\d+)?"
DATE = r"\d{4}-\d{2}-\d{2}"
FOLIO_RE = re.compile(r"^Folio \S+ \| (.+?) \| ISIN (\S+)\s*$")
CAS_TXN_RE = re.compile(rf"^({DATE})\s+(.+?)\s+({NUM})\s+({NUM})\s+({NUM})\s*$")
CLOSING_RE = re.compile(rf"^Closing units ({NUM})\s+NAV ({NUM})")
BANK_PDF_RE = re.compile(rf"^({DATE})\s+(.+?)\s+({NUM})\s+({NUM})$")

CAS_KINDS = {"purchase": "buy", "sip purchase": "sip", "redemption": "redemption", "sale": "sell", "dividend": "dividend"}
BUY_KINDS = {"buy", "sip"}
INCOME_KEYWORDS = (("SALARY", "salary"), ("INTEREST", "interest"))


def _dec(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))


def financial_year(day: date) -> str:
    """Indian financial year runs April to March: 2026-04-01 is in 2026-27."""
    start = day.year if day.month >= 4 else day.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


@dataclass
class Records:
    kind: str
    holdings: list[dict] = field(default_factory=list)
    transactions: list[dict] = field(default_factory=list)
    income: list[dict] = field(default_factory=list)
    skipped_lines: int = 0

    def to_payload(self) -> dict:
        return {"kind": self.kind, "holdings": self.holdings, "transactions": self.transactions, "income": self.income}


def _parse_cas(text: str) -> Records:
    records = Records(kind="cas")
    current: dict | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if match := FOLIO_RE.match(line):
            current = {"fund_name": mask_text(match.group(1)), "isin": match.group(2), "_txns": []}
            records.holdings.append(current)
        elif match := CAS_TXN_RE.match(line):
            kind = CAS_KINDS.get(match.group(2).strip().lower())
            if current is None or kind is None:
                records.skipped_lines += 1
                continue
            current["_txns"].append({
                "occurred_on": date.fromisoformat(match.group(1)).isoformat(), "kind": kind,
                "amount": _dec(match.group(3)), "units": _dec(match.group(5)),
                "description": mask_text(match.group(2).strip()),
            })
        elif match := CLOSING_RE.match(line):
            if current is not None:
                current["units"] = str(_dec(match.group(1)))
                current["current_nav"] = str(_dec(match.group(2)))
            current = None
        else:
            records.skipped_lines += 1

    for holding in records.holdings:
        txns = holding.pop("_txns")
        if "units" not in holding:
            # No closing line, so the holding cannot be stated. Skip it and its transactions.
            records.skipped_lines += 1 + len(txns)
            continue
        buys = [t for t in txns if t["kind"] in BUY_KINDS]
        total_units = sum((t["units"] for t in buys), Decimal("0"))
        if total_units > 0:
            avg = sum((t["amount"] for t in buys), Decimal("0")) / total_units
            holding["avg_cost"] = str(avg.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
        for t in txns:
            records.transactions.append({
                "holding_isin": holding["isin"], "occurred_on": t["occurred_on"], "kind": t["kind"],
                "amount": str(t["amount"].quantize(Decimal("0.01"))), "units": str(t["units"]),
                "description": t["description"],
            })
    return records


def _bank_records(records: Records, rows: list[tuple[date, str, Decimal]]) -> Records:
    """rows hold (date, description, signed amount). Only credits that are salary or interest become income."""
    for occurred, description, amount in rows:
        if amount <= 0:
            continue
        upper = description.upper()
        kind = next((k for keyword, k in INCOME_KEYWORDS if keyword in upper), None)
        if kind is None:
            continue
        records.income.append({
            "financial_year": financial_year(occurred), "kind": kind,
            "amount": str(amount.quantize(Decimal("0.01"))),
        })
    return records


def _parse_bank_csv(text: str) -> Records:
    records = Records(kind="bank")
    rows: list[tuple[date, str, Decimal]] = []
    for row in csv.DictReader(io.StringIO(text)):
        try:
            occurred = date.fromisoformat(row["date"].strip())
            credit, debit = (row.get("credit") or "").strip(), (row.get("debit") or "").strip()
            amount = _dec(credit) if credit else -_dec(debit)
        except (KeyError, ValueError, ArithmeticError):
            records.skipped_lines += 1
            continue
        rows.append((occurred, mask_text(row.get("description", "").strip()), amount))
    return _bank_records(records, rows)


def _parse_bank_pdf(text: str) -> Records:
    """A PDF row has an amount and a running balance. The sign comes from balance continuity: the previous
    balance plus the amount is a credit, minus the amount is a debit. The first row has no previous balance,
    so its sign comes from a CREDIT/CR keyword in the description."""
    records = Records(kind="bank")
    rows: list[tuple[date, str, Decimal]] = []
    raw_rows: list[tuple[date, str, Decimal, Decimal]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        match = BANK_PDF_RE.match(line)
        if not match:
            if re.match(DATE, line):
                records.skipped_lines += 1
            continue
        raw_rows.append((date.fromisoformat(match.group(1)), mask_text(match.group(2).strip()),
                         _dec(match.group(3)), _dec(match.group(4))))

    for index, (occurred, description, amount, balance) in enumerate(raw_rows):
        if index == 0:
            # No previous balance. The first row is trusted only if the next row reconciles from its balance.
            if len(raw_rows) < 2 or _sign(balance, raw_rows[1][2], raw_rows[1][3]) is None:
                records.skipped_lines += 1
                continue
            sign = 1 if re.search(r"\bCR(EDIT)?\b", description) else -1
        else:
            sign = _sign(raw_rows[index - 1][3], amount, balance)
            if sign is None:
                records.skipped_lines += 1
                continue
        rows.append((occurred, description, sign * amount))
    return _bank_records(records, rows)


def _sign(previous: Decimal, amount: Decimal, balance: Decimal) -> int | None:
    """+1 if previous + amount is the balance (credit), -1 if previous - amount is (debit), else None."""
    if previous + amount == balance:
        return 1
    if previous - amount == balance:
        return -1
    return None


def parse_statement(text: str) -> Records | None:
    if "ISIN " in text and "Folio " in text:
        return _parse_cas(text)
    if text.lstrip()[:40].lower().startswith("date,description"):
        return _parse_bank_csv(text)
    if "Account Statement" in text:
        return _parse_bank_pdf(text)
    return None
