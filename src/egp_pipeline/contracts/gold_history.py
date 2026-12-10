"""Contracts for the freegoldapi.com gold price history."""

import datetime

from pydantic import BaseModel, ConfigDict, Field


class GoldPriceRow(BaseModel):
    """One row of the raw payload; new fields are ignored, missing or mistyped ones raise."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    date: datetime.date
    price: float  # positivity is enforced on GoldPrice, the rows we keep, not on unused sources
    source: str


class GoldPrice(BaseModel):
    """Gold in USD per troy ounce for one month (``month`` is the first day)."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    month: datetime.date
    usd_per_troy_oz: float = Field(gt=0)
