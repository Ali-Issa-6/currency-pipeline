"""Shared HTTP plumbing for every source client.

``get_json`` retries what is worth retrying (HTTP 429, 5xx and network errors) with
exponential backoff, waits as long as a ``Retry-After`` header asks, and fails fast on
any other 4xx so a bad request never hides behind retries.
"""

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import httpx
from tenacity import RetryCallState, Retrying, retry_if_exception, stop_after_attempt

USER_AGENT = "egp-pipeline/0.1 (+https://github.com/Ali-Issa-6/currency-pipeline)"
MAX_BACKOFF_SECONDS = 60.0


@dataclass(frozen=True)
class SourceResponse[T]:
    """One API response: exactly what was received, plus the records validated from it."""

    url: str
    payload: Any
    records: list[T]


def make_client(timeout: float = 30.0) -> httpx.Client:
    """An HTTP client with this project's User-Agent and timeout."""
    return httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=timeout)


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return code == 429 or code >= 500
    return isinstance(exc, httpx.TransportError)


def _wait_seconds(state: RetryCallState) -> float:
    exc = state.outcome.exception() if state.outcome else None
    if isinstance(exc, httpx.HTTPStatusError):
        retry_after = exc.response.headers.get("Retry-After", "")
        if retry_after.isdigit():  # the HTTP-date form is rare; backoff covers it
            return float(retry_after)
    return min(2.0 ** (state.attempt_number - 1), MAX_BACKOFF_SECONDS)


def get_json(
    client: httpx.Client,
    url: str,
    *,
    params: Mapping[str, str] | None = None,
    max_attempts: int = 5,
    sleep: Callable[[float], None] = time.sleep,
) -> Any:
    """GET ``url`` and return the parsed JSON body.

    Raises ``httpx.HTTPStatusError`` for a non-retryable status, or for the last retryable
    one once ``max_attempts`` is used up, and ``httpx.TransportError`` likewise.
    """
    retrying = Retrying(
        stop=stop_after_attempt(max_attempts),
        wait=_wait_seconds,
        retry=retry_if_exception(_is_retryable),
        sleep=sleep,
        reraise=True,
    )
    for attempt in retrying:
        with attempt:
            response = client.get(url, params=params)
            response.raise_for_status()
            return response.json()
    raise AssertionError("unreachable: tenacity either returns or reraises")
