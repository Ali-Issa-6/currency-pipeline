"""Tests for the currency-api client: primary/fallback logic and date checks."""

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
from egp_pipeline.sources.currency_api import FALLBACK_URL, PRIMARY_URL, fetch_day

FIXTURES = Path(__file__).parents[2] / "fixtures" / "currency_api"
DAY = date(2024, 3, 6)
PRIMARY = PRIMARY_URL.format(day=DAY.isoformat())
FALLBACK = FALLBACK_URL.format(day=DAY.isoformat())


def _load(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def client() -> Iterator[httpx.Client]:
    with make_client() as c:
        yield c


@pytest.fixture
def sleeps() -> list[float]:
    return []


@respx.mock
def test_primary_success_keeps_only_requested_assets(
    client: httpx.Client, sleeps: list[float]
) -> None:
    payload = _load("egp_2024-03-06.json")
    respx.get(PRIMARY).respond(200, json=payload)

    result = fetch_day(client, DAY, sleep=sleeps.append)

    assert result is not None
    assert result.url == PRIMARY
    assert result.payload == payload
    assert {r.asset for r in result.records} == {"XAU", "XAG", "BTC", "ETH"}
    assert all(r.date == DAY for r in result.records)


@respx.mock
def test_primary_404_falls_back(client: httpx.Client, sleeps: list[float]) -> None:
    respx.get(PRIMARY).respond(404)
    respx.get(FALLBACK).respond(200, json=_load("egp_2024-03-06.json"))

    result = fetch_day(client, DAY, sleep=sleeps.append)

    assert result is not None
    assert result.url == FALLBACK


@respx.mock
def test_both_404_returns_none(client: httpx.Client, sleeps: list[float]) -> None:
    respx.get(PRIMARY).respond(404)
    respx.get(FALLBACK).respond(404)

    assert fetch_day(client, DAY, sleep=sleeps.append) is None


@respx.mock
def test_primary_5xx_exhausted_uses_fallback(client: httpx.Client, sleeps: list[float]) -> None:
    primary = respx.get(PRIMARY).respond(503)
    respx.get(FALLBACK).respond(200, json=_load("egp_2024-03-06.json"))

    result = fetch_day(client, DAY, sleep=sleeps.append)

    assert result is not None
    assert result.url == FALLBACK
    assert primary.call_count == 5


@respx.mock
def test_primary_403_raises_without_fallback(client: httpx.Client, sleeps: list[float]) -> None:
    respx.get(PRIMARY).respond(403)
    fallback = respx.get(FALLBACK).respond(200, json=_load("egp_2024-03-06.json"))

    with pytest.raises(httpx.HTTPStatusError):
        fetch_day(client, DAY, sleep=sleeps.append)

    assert not fallback.called


@respx.mock
def test_fallback_500_after_primary_404_raises(client: httpx.Client, sleeps: list[float]) -> None:
    respx.get(PRIMARY).respond(404)
    respx.get(FALLBACK).respond(500)

    with pytest.raises(httpx.HTTPStatusError):
        fetch_day(client, DAY, sleep=sleeps.append)


@respx.mock
def test_primary_5xx_then_fallback_404_raises(client: httpx.Client, sleeps: list[float]) -> None:
    respx.get(PRIMARY).respond(503)
    respx.get(FALLBACK).respond(404)

    with pytest.raises(httpx.HTTPStatusError):
        fetch_day(client, DAY, sleep=sleeps.append)


@respx.mock
def test_date_mismatch_raises(client: httpx.Client, sleeps: list[float]) -> None:
    respx.get(PRIMARY).respond(200, json={**_load("egp_2024-03-06.json"), "date": "2024-03-07"})

    with pytest.raises(ValueError, match="2024-03-07"):
        fetch_day(client, DAY, sleep=sleeps.append)


@respx.mock
def test_missing_asset_is_just_absent(client: httpx.Client, sleeps: list[float]) -> None:
    respx.get(PRIMARY).respond(200, json=_load("egp_missing_assets.json"))

    result = fetch_day(client, DAY, sleep=sleeps.append)

    assert result is not None
    assert {r.asset for r in result.records} == {"BTC", "ETH"}


@respx.mock
def test_malformed_payload_raises_validation_error(
    client: httpx.Client, sleeps: list[float]
) -> None:
    respx.get(PRIMARY).respond(200, json={"date": "2024-03-06", "usd": 1})

    with pytest.raises(ValidationError):
        fetch_day(client, DAY, sleep=sleeps.append)


@pytest.mark.live
def test_live_fetch_real_day(client: httpx.Client) -> None:
    result = fetch_day(client, DAY)

    assert result is not None
    assert {r.asset for r in result.records} == {"XAU", "XAG", "BTC", "ETH"}
