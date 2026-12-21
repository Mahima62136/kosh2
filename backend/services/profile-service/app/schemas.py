"""Request bodies. extra="forbid" refuses any field not listed here, so personal data cannot slip in unnoticed."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ISIN = r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$"
FINANCIAL_YEAR = r"^\d{4}-\d{2}$"


class HoldingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fund_name: str = Field(min_length=1, max_length=200)
    isin: str | None = Field(default=None, pattern=ISIN)
    units: Decimal = Field(gt=0)
    avg_cost: Decimal = Field(ge=0)
    current_nav: Decimal | None = Field(default=None, ge=0)


class TransactionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    holding_id: int | None = Field(default=None, gt=0)
    occurred_on: date
    kind: Literal["buy", "sell", "sip", "dividend", "redemption"]
    amount: Decimal = Field(gt=0)
    units: Decimal | None = Field(default=None, ge=0)
    description: str | None = Field(default=None, max_length=200)


class IncomeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    financial_year: str = Field(pattern=FINANCIAL_YEAR)
    kind: Literal["salary", "interest", "dividend", "rent", "other"]
    amount: Decimal = Field(ge=0)


class LoanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lender: str = Field(min_length=1, max_length=100)
    principal: Decimal = Field(gt=0)
    annual_rate: Decimal = Field(ge=0, le=100)
    tenure_months: int = Field(ge=1, le=600)
    outstanding: Decimal | None = Field(default=None, ge=0)
