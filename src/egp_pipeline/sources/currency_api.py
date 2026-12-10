"""Client for the fawazahmed0 currency-api: daily metals and crypto priced in EGP."""

import time
from collections.abc import Callable, Sequence
from datetime import date

import httpx

from egp_pipeline.contracts.currency_api import ASSETS, CurrencyApiRate, parse_file
from egp_pipeline.sources.base import SourceResponse, get_json

PRIMARY_URL = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{day}/v1/currencies/egp.json"
FALLBACK_URL = "https://{day}.currency-api.pages.dev/v1/currencies/egp.json"


def _is_not_found(error: httpx.HTTPError) -> bool:
    return isinstance(error, httpx.HTTPStatusError) and error.response.status_code == 404


def _worth_trying_fallback(error: httpx.HTTPError) -> bool:
    """404, rate limits, server errors and network errors; other 4xx mean a bad request."""
    if isinstance(error, httpx.TransportError):
        return True
    if isinstance(error, httpx.HTTPStatusError):
        code = error.response.status_code
        return code in (404, 429) or code >= 500
    return False


def fetch_day(
    client: httpx.Client,
    day: date,
    *,
    assets: Sequence[str] = ASSETS,
    sleep: Callable[[float], None] = time.sleep,
) -> SourceResponse[CurrencyApiRate] | None:
    """Fetch one day's rates for ``assets``; ``None`` if neither mirror has that date.

    The fallback mirror is tried when the primary says 404 or keeps failing (5xx, network).
    Raises ``ValueError`` if the file is for a different date than requested.
    """
    url = PRIMARY_URL.format(day=day.isoformat())
    try:
        payload = get_json(client, url, sleep=sleep)
    except httpx.HTTPError as primary_error:
        if not _worth_trying_fallback(primary_error):
            raise
        url = FALLBACK_URL.format(day=day.isoformat())
        try:
            payload = get_json(client, url, sleep=sleep)
        except httpx.HTTPError as fallback_error:
            if _is_not_found(primary_error) and _is_not_found(fallback_error):
                return None  # neither mirror has this date: no data, not a failure
            raise
    records = parse_file(payload, assets)
    if payload["date"] != day.isoformat():
        raise ValueError(f"{url} returned data for {payload['date']}, expected {day}")
    return SourceResponse(url=url, payload=payload, records=records)
