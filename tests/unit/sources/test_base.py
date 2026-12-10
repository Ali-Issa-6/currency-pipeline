"""Tests for the shared HTTP helper: retries, backoff, Retry-After and fail-fast on 4xx."""

from collections.abc import Iterator

import httpx
import pytest
import respx

from egp_pipeline.sources.base import USER_AGENT, get_json, make_client

URL = "https://api.example.test/data"


@pytest.fixture
def client() -> Iterator[httpx.Client]:
    with make_client() as c:
        yield c


@pytest.fixture
def sleeps() -> list[float]:
    return []


@respx.mock
def test_returns_parsed_json_and_sends_user_agent(client: httpx.Client) -> None:
    route = respx.get(URL).respond(200, json={"ok": True})

    assert get_json(client, URL) == {"ok": True}
    assert route.calls.last.request.headers["User-Agent"] == USER_AGENT


@respx.mock
def test_passes_query_params(client: httpx.Client) -> None:
    route = respx.get(URL, params={"from": "2024-01-01"}).respond(200, json=[])

    get_json(client, URL, params={"from": "2024-01-01"})

    assert route.called


@respx.mock
def test_retries_server_error_with_exponential_backoff(
    client: httpx.Client, sleeps: list[float]
) -> None:
    respx.get(URL).mock(
        side_effect=[httpx.Response(503), httpx.Response(502), httpx.Response(200, json=1)]
    )

    assert get_json(client, URL, sleep=sleeps.append) == 1
    assert sleeps == [1.0, 2.0]


@respx.mock
def test_429_waits_as_long_as_retry_after_says(client: httpx.Client, sleeps: list[float]) -> None:
    respx.get(URL).mock(
        side_effect=[httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json=1)]
    )

    assert get_json(client, URL, sleep=sleeps.append) == 1
    assert sleeps == [7.0]


@respx.mock
def test_client_error_fails_fast_without_retry(client: httpx.Client, sleeps: list[float]) -> None:
    route = respx.get(URL).respond(404)

    with pytest.raises(httpx.HTTPStatusError) as exc:
        get_json(client, URL, sleep=sleeps.append)

    assert exc.value.response.status_code == 404
    assert route.call_count == 1
    assert sleeps == []


@respx.mock
def test_gives_up_after_max_attempts(client: httpx.Client, sleeps: list[float]) -> None:
    route = respx.get(URL).respond(500)

    with pytest.raises(httpx.HTTPStatusError):
        get_json(client, URL, max_attempts=4, sleep=sleeps.append)

    assert route.call_count == 4
    assert sleeps == [1.0, 2.0, 4.0]


@respx.mock
def test_retries_network_errors(client: httpx.Client, sleeps: list[float]) -> None:
    respx.get(URL).mock(side_effect=[httpx.ConnectError("down"), httpx.Response(200, json=1)])

    assert get_json(client, URL, sleep=sleeps.append) == 1
    assert sleeps == [1.0]
