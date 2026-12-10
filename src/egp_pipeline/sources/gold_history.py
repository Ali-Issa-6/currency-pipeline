"""Gold price history in USD (freegoldapi.com): the frozen World Bank monthly series."""

import time
from collections.abc import Callable
from datetime import date
from typing import Any

import httpx
from pydantic import TypeAdapter

from egp_pipeline.contracts.gold_history import GoldPrice, GoldPriceRow
from egp_pipeline.sources.base import SourceResponse, get_json

URL = "https://freegoldapi.com/data/latest.json"
WORLD_BANK_SOURCE = "worldbank"
HISTORY_START = date(1994, 1, 1)
HISTORY_END = date(2024, 2, 29)  # daily gold from another source starts 2024-03-02

_ROWS = TypeAdapter(list[GoldPriceRow])


def _month_range(start: date, end: date) -> list[date]:
    months: list[date] = []
    month = start.replace(day=1)
    while month <= end:
        months.append(month)
        month = date(month.year + month.month // 12, month.month % 12 + 1, 1)
    return months


def parse_history(
    payload: Any, start: date = HISTORY_START, end: date = HISTORY_END
) -> list[GoldPrice]:
    """Validate every row, keep World Bank months in [start, end], sorted by month.

    Raises ``ValueError`` naming the month if a month has conflicting prices or is missing: the
    history is frozen, so any gap means the upstream file changed.
    """
    rows = [
        r
        for r in _ROWS.validate_python(payload)
        if r.source == WORLD_BANK_SOURCE and start <= r.date <= end
    ]
    prices: dict[date, set[float]] = {}
    for r in rows:
        prices.setdefault(r.date.replace(day=1), set()).add(r.price)
    for month, seen in sorted(prices.items()):
        if len(seen) > 1:  # the real file repeats 2021-01 verbatim; only conflicts are errors
            raise ValueError(f"conflicting gold prices for month {month:%Y-%m}")
    for month in _month_range(start, end):
        if month not in prices:
            raise ValueError(f"missing gold price for month {month:%Y-%m}")
    return [GoldPrice(month=m, usd_per_troy_oz=next(iter(prices[m]))) for m in sorted(prices)]


def fetch_history(
    client: httpx.Client, *, sleep: Callable[[float], None] = time.sleep
) -> SourceResponse[GoldPrice]:
    """Fetch the history file once and return the raw payload plus the validated months."""
    payload = get_json(client, URL, sleep=sleep)
    return SourceResponse(url=URL, payload=payload, records=parse_history(payload))
