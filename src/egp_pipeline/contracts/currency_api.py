"""Contract for the fawazahmed0 currency-api daily file (units of each asset per 1 EGP)."""

import datetime
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

ASSETS = ("XAU", "XAG", "BTC", "ETH")


class CurrencyApiFile(BaseModel):
    """One day's file: ``{"date": ..., "egp": {"usd": 0.0203, ...}}``."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    date: datetime.date
    egp: dict[str, float]


class CurrencyApiRate(BaseModel):
    """How many units of ``asset`` (upper-case code) one EGP buys on ``date``."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    date: datetime.date
    asset: str
    units_per_egp: float = Field(gt=0)


def parse_file(payload: Any, assets: Sequence[str] = ASSETS) -> list[CurrencyApiRate]:
    """Validate a daily file and keep the requested assets; absent ones are skipped."""
    file = CurrencyApiFile.model_validate(payload)
    return [
        CurrencyApiRate(date=file.date, asset=a.upper(), units_per_egp=file.egp[a.lower()])
        for a in assets
        if a.lower() in file.egp
    ]
