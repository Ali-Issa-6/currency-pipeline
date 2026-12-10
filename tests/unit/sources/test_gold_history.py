"""Tests for the gold history client: filtering, normalisation, completeness and fetching."""

import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from pydantic import ValidationError

from egp_pipeline.sources.base import make_client
from egp_pipeline.sources.gold_history import URL, fetch_history, parse_history

FIXTURE = Path(__file__).parent.parent.parent / "fixtures" / "gold_history" / "latest_trimmed.json"
START = date(1994, 1, 1)
END = date(1994, 6, 30)


def _row(day: str, price: float = 100.0, source: str = "worldbank") -> dict[str, Any]:
    return {"date": day, "price": price, "source": source}


def _months(*days: str) -> list[dict[str, Any]]:
    return [_row(d) for d in days]


@pytest.fixture
def payload() -> list[dict[str, Any]]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


@pytest.fixture
def client() -> Iterator[httpx.Client]:
    with make_client() as c:
        yield c


def test_zero_price_in_an_unused_source_does_not_break_the_load(
    payload: list[dict[str, Any]],
) -> None:
    payload.append(_row("1300-01-01", price=0, source="measuringworth_british (GBP)"))

    assert len(parse_history(payload, START, END)) == 6


def test_keeps_only_world_bank_rows_in_window(payload: list[dict[str, Any]]) -> None:
    records = parse_history(payload, START, END)

    assert [r.month for r in records] == [date(1994, m, 1) for m in range(1, 7)]


def test_months_are_sorted() -> None:
    rows = _months("1994-03-01", "1994-01-01", "1994-02-01")

    records = parse_history(rows, START, date(1994, 3, 31))

    assert [r.month for r in records] == [date(1994, 1, 1), date(1994, 2, 1), date(1994, 3, 1)]


def test_dates_are_normalised_to_first_of_month() -> None:
    records = parse_history(_months("1994-01-15", "1994-02-28"), START, date(1994, 2, 28))

    assert [r.month for r in records] == [date(1994, 1, 1), date(1994, 2, 1)]


def test_other_sources_do_not_count_as_months() -> None:
    rows = [*_months("1994-01-01"), _row("1994-02-01", source="yahoo_finance")]

    with pytest.raises(ValueError, match="1994-02"):
        parse_history(rows, START, date(1994, 2, 28))


def test_missing_month_raises_naming_it() -> None:
    rows = _months("1994-01-01", "1994-03-01")

    with pytest.raises(ValueError, match="1994-02"):
        parse_history(rows, START, date(1994, 3, 31))


def test_conflicting_duplicate_month_raises_naming_it() -> None:
    rows = [*_months("1994-01-01", "1994-02-01"), _row("1994-02-01", price=101.0)]

    with pytest.raises(ValueError, match="1994-02"):
        parse_history(rows, START, date(1994, 2, 28))


def test_identical_duplicate_row_is_collapsed() -> None:
    # The real file repeats 2021-01-01 verbatim.
    rows = _months("1994-01-01", "1994-02-01", "1994-02-01")

    records = parse_history(rows, START, date(1994, 2, 28))

    assert [r.month for r in records] == [date(1994, 1, 1), date(1994, 2, 1)]


def test_malformed_row_raises_validation_error() -> None:
    rows = [*_months("1994-01-01"), {"date": "1994-02-01", "price": "n/a", "source": "worldbank"}]

    with pytest.raises(ValidationError):
        parse_history(rows, START, date(1994, 2, 28))


def test_non_list_payload_raises_validation_error() -> None:
    with pytest.raises(ValidationError):
        parse_history({"data": []}, START, END)


@respx.mock
def test_fetch_history_requests_url_once_and_validates(
    client: httpx.Client, payload: list[dict[str, Any]]
) -> None:
    # Default window is 1994-01..2024-02 (362 months); synthesise it, plus the real extras.
    months = [(1994 + n // 12, n % 12 + 1) for n in range(362)]
    others = [r for r in payload if r["source"] != "worldbank"]
    full = others + [_row(f"{y}-{m:02d}-01") for y, m in months]
    route = respx.get(URL).respond(200, json=full)

    result = fetch_history(client, sleep=lambda _: None)

    assert route.call_count == 1
    assert result.url == URL
    assert result.payload == full
    assert len(result.records) == 362


@pytest.mark.live
def test_live_history_is_complete(client: httpx.Client) -> None:
    result = fetch_history(client)

    assert len(result.records) == 362
