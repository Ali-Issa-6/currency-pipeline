"""Tests for the World Bank client: URLs, pagination, errors. No network."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from pydantic import ValidationError

from egp_pipeline.contracts.world_bank import WorldBankApiError
from egp_pipeline.sources import world_bank
from egp_pipeline.sources.base import make_client
from egp_pipeline.sources.world_bank import BASE_URL, INDICATORS, fetch_indicator

FIXTURES = Path(__file__).parent.parent.parent / "fixtures" / "world_bank"
URL = BASE_URL.format(code="SP.POP.TOTL")


def load(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def client() -> Iterator[httpx.Client]:
    with make_client() as c:
        yield c


def test_indicators_are_the_six_expected() -> None:
    assert set(INDICATORS) == {
        "NY.GDP.MKTP.CD",
        "FP.CPI.TOTL.ZG",
        "FP.CPI.TOTL",
        "SL.UEM.TOTL.ZS",
        "SP.POP.TOTL",
        "PA.NUS.FCRF",
    }


@respx.mock
def test_first_page_url_and_params(client: httpx.Client) -> None:
    route = respx.get(URL).respond(200, json=load("SP.POP.TOTL.json"))

    [resp] = fetch_indicator(client, "SP.POP.TOTL")

    assert dict(route.calls.last.request.url.params) == {"format": "json", "per_page": "200"}
    assert resp.url == f"{URL}?format=json&per_page=200"
    assert resp.payload == load("SP.POP.TOTL.json")
    assert {r.year for r in resp.records} >= {1960, 2024}


@respx.mock
def test_two_pages_make_two_requests(client: httpx.Client) -> None:
    route = respx.get(URL).mock(
        side_effect=[
            httpx.Response(200, json=load("page1of2.json")),
            httpx.Response(200, json=load("page2of2.json")),
        ]
    )

    responses = fetch_indicator(client, "SP.POP.TOTL")

    assert route.call_count == 2
    assert route.calls[1].request.url.params["page"] == "2"
    assert [r.year for resp in responses for r in resp.records] == [2025, 2024]


@respx.mock
def test_null_values_are_kept_as_none(client: httpx.Client) -> None:
    respx.get(URL).mock(
        side_effect=[
            httpx.Response(200, json=load("page1of2.json")),
            httpx.Response(200, json=load("page2of2.json")),
        ]
    )

    responses = fetch_indicator(client, "SP.POP.TOTL")

    assert responses[1].records[0].value is None


@respx.mock
def test_null_observations_give_no_records(client: httpx.Client) -> None:
    respx.get(URL).respond(200, json=load("null_observations.json"))

    [resp] = fetch_indicator(client, "SP.POP.TOTL")

    assert resp.records == []


@respx.mock
def test_api_error_payload_raises(client: httpx.Client) -> None:
    respx.get(URL).respond(200, json=load("error.json"))

    with pytest.raises(WorldBankApiError, match="not valid"):
        fetch_indicator(client, "SP.POP.TOTL")


@respx.mock
def test_unknown_code_raises_before_any_request(client: httpx.Client) -> None:
    with pytest.raises(ValueError, match="XX\\.UNKNOWN"):
        fetch_indicator(client, "XX.UNKNOWN")

    assert not respx.calls


@respx.mock
def test_page_cap_is_enforced(client: httpx.Client) -> None:
    payload = load("page1of2.json")
    payload[0]["pages"] = world_bank.MAX_PAGES + 1
    route = respx.get(URL).respond(200, json=payload)

    with pytest.raises(ValueError, match="pages"):
        fetch_indicator(client, "SP.POP.TOTL")

    assert route.call_count == 1


@respx.mock
def test_malformed_observation_raises_validation_error(client: httpx.Client) -> None:
    payload = load("SP.POP.TOTL.json")
    payload[1][0]["date"] = "not-a-year"
    respx.get(URL).respond(200, json=payload)

    with pytest.raises(ValidationError):
        fetch_indicator(client, "SP.POP.TOTL")


@pytest.mark.live
def test_live_population_history() -> None:
    with make_client() as client:
        responses = fetch_indicator(client, "SP.POP.TOTL")

    years = {r.year for resp in responses for r in resp.records}
    assert 1960 in years
