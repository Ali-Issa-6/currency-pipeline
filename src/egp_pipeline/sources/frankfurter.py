"""Frankfurter API v2 client: EGP-based fiat rates, fetched one calendar year per request.

The API answers rapid-fire calls with HTTP 429, so requests are paced by ``pause_seconds``.
"""

import time
from collections.abc import Callable, Sequence
from datetime import date

import httpx

from egp_pipeline.contracts.frankfurter import FrankfurterRate, parse_rates
from egp_pipeline.sources.base import SourceResponse, get_json

BASE_URL = "https://api.frankfurter.dev/v2"
QUOTES = ("USD", "EUR", "GBP", "SAR", "AED", "CNY")
PAUSE_SECONDS = 2.0


def _year_chunks(start: date, end: date) -> list[tuple[date, date]]:
    return [
        (max(start, date(year, 1, 1)), min(end, date(year, 12, 31)))
        for year in range(start.year, end.year + 1)
    ]


def fetch_rates(
    client: httpx.Client,
    start: date,
    end: date,
    *,
    quotes: Sequence[str] = QUOTES,
    pause_seconds: float = PAUSE_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
) -> list[SourceResponse[FrankfurterRate]]:
    """Fetch EGP-base rates for ``quotes`` over [start, end], one request per calendar year."""
    if start > end:
        raise ValueError(f"start {start} is after end {end}")
    if not quotes:
        raise ValueError("quotes must not be empty")

    url = f"{BASE_URL}/rates"
    responses: list[SourceResponse[FrankfurterRate]] = []
    for i, (chunk_start, chunk_end) in enumerate(_year_chunks(start, end)):
        if i:
            sleep(pause_seconds)
        params = {
            "from": chunk_start.isoformat(),
            "to": chunk_end.isoformat(),
            "base": "EGP",
            "quotes": ",".join(quotes),
        }
        payload = get_json(client, url, params=params, sleep=sleep)
        responses.append(
            SourceResponse(str(httpx.URL(url, params=params)), payload, parse_rates(payload))
        )
    return responses
