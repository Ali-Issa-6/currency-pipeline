"""Tests for the Frankfurter client: yearly chunking, pacing, validation and retries."""

import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from pydantic import ValidationError

from egp_pipeline.contracts.frankfurter import FrankfurterRate
from egp_pipeline.sources.base import make_client
from egp_pipeline.sources.frankfurter import BASE_URL, PAUSE_SECONDS, QUOTES, fetch_rates

FIXTURES = Path(__file__).parent.parent.parent / "fixtures" / "frankfurter"
RATES_URL = f"{BASE_URL}/rates"


def load(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def client() -> Iterator[httpx.Client]:
    with make_client() as c:
        yield c


@pytest.fixture
def sleeps() -> list[float]:
    return []


@respx.mock
def test_single_chunk_url_and_params(client: httpx.Client, sleeps: list[float]) -> None:
    route = respx.get(RATES_URL).respond(200, json=load("rates_2024_01.json"))

    result = fetch_rates(client, date(2024, 1, 2), date(2024, 1, 12), sleep=sleeps.append)

    assert len(result) == 1
    params = route.calls.last.request.url.params
    assert dict(params) == {
        "from": "2024-01-02",
        "to": "2024-01-12",
        "base": "EGP",
        "quotes": ",".join(QUOTES),
    }
    assert result[0].url.startswith(f"{RATES_URL}?from=2024-01-02&to=2024-01-12&base=EGP")
    assert result[0].payload == load("rates_2024_01.json")


@respx.mock
def test_custom_quotes(client: httpx.Client, sleeps: list[float]) -> None:
    route = respx.get(RATES_URL).respond(200, json=[])

    fetch_rates(
        client, date(2024, 1, 2), date(2024, 1, 3), quotes=["USD", "EUR"], sleep=sleeps.append
    )

    assert route.calls.last.request.url.params["quotes"] == "USD,EUR"


@respx.mock
def test_full_history_is_one_request_per_year(client: httpx.Client, sleeps: list[float]) -> None:
    route = respx.get(RATES_URL).respond(200, json=[])

    fetch_rates(client, date(1994, 3, 24), date(2026, 12, 9), sleep=sleeps.append)

    spans = [(c.request.url.params["from"], c.request.url.params["to"]) for c in route.calls]
    assert len(spans) == 33
    assert spans[0] == ("1994-03-24", "1994-12-31")
    assert spans[1] == ("1995-01-01", "1995-12-31")
    assert spans[-2] == ("2025-01-01", "2025-12-31")
    assert spans[-1] == ("2026-01-01", "2026-12-09")


@respx.mock
def test_single_day_is_one_request(client: httpx.Client, sleeps: list[float]) -> None:
    route = respx.get(RATES_URL).respond(200, json=[])

    fetch_rates(client, date(2024, 5, 6), date(2024, 5, 6), sleep=sleeps.append)

    assert route.call_count == 1
    assert route.calls.last.request.url.params["from"] == "2024-05-06"
    assert route.calls.last.request.url.params["to"] == "2024-05-06"


def test_start_after_end_raises(client: httpx.Client) -> None:
    with pytest.raises(ValueError, match="start"):
        fetch_rates(client, date(2024, 2, 1), date(2024, 1, 1))


def test_empty_quotes_raises(client: httpx.Client) -> None:
    with pytest.raises(ValueError, match="quotes"):
        fetch_rates(client, date(2024, 1, 1), date(2024, 1, 2), quotes=[])


@respx.mock
def test_pauses_between_requests_only(client: httpx.Client, sleeps: list[float]) -> None:
    respx.get(RATES_URL).respond(200, json=[])

    fetch_rates(client, date(2022, 6, 1), date(2024, 6, 1), pause_seconds=1.5, sleep=sleeps.append)

    assert sleeps == [1.5, 1.5]


@respx.mock
def test_default_pause_is_used(client: httpx.Client, sleeps: list[float]) -> None:
    respx.get(RATES_URL).respond(200, json=[])

    fetch_rates(client, date(2023, 6, 1), date(2024, 6, 1), sleep=sleeps.append)

    assert sleeps == [PAUSE_SECONDS]


@respx.mock
def test_records_are_validated_models(client: httpx.Client, sleeps: list[float]) -> None:
    respx.get(RATES_URL).respond(200, json=load("rates_2024_01.json"))

    [response] = fetch_rates(client, date(2024, 1, 2), date(2024, 1, 12), sleep=sleeps.append)

    assert response.records
    assert all(isinstance(r, FrankfurterRate) for r in response.records)
    assert response.records[0].date == date(2024, 1, 2)
    assert response.records[0].base == "EGP"


@respx.mock
def test_malformed_payload_raises(client: httpx.Client, sleeps: list[float]) -> None:
    respx.get(RATES_URL).respond(200, json=load("malformed.json"))

    with pytest.raises(ValidationError):
        fetch_rates(client, date(2024, 1, 2), date(2024, 1, 3), sleep=sleeps.append)


@respx.mock
def test_429_is_retried(client: httpx.Client, sleeps: list[float]) -> None:
    route = respx.get(RATES_URL).mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "7"}),
            httpx.Response(200, json=load("rates_2024_01.json")),
        ]
    )

    [response] = fetch_rates(client, date(2024, 1, 2), date(2024, 1, 12), sleep=sleeps.append)

    assert route.call_count == 2
    assert sleeps == [7.0]
    assert response.records


@pytest.mark.live
def test_live_frankfurter() -> None:
    with make_client() as client:
        [response] = fetch_rates(client, date(2024, 1, 2), date(2024, 1, 12))

    assert {r.quote for r in response.records} == set(QUOTES)
