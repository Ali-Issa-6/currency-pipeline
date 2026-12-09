"""Shared helpers for the phase 0 data probe.

Standard library only, so the probe runs on any machine with Python 3.10+
and nothing installed.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable, Iterable, Optional

USER_AGENT = "currency-pipeline-probe/0.1"


@dataclass
class FetchResult:
    status: Optional[int]
    data: Any
    url: str
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.status == 200 and self.error is None


Fetcher = Callable[[str], FetchResult]


def fetch_json(url: str, timeout: float = 30.0, retries: int = 3, backoff: float = 1.0) -> FetchResult:
    """GET a URL and parse JSON. Retries on network errors, 429 and 5xx. Never raises."""
    last_error = None
    for attempt in range(retries):
        wait = backoff * (2 ** attempt)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return FetchResult(resp.status, json.loads(resp.read().decode("utf-8")), url)
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                last_error = f"HTTP {e.code}"
                retry_after = e.headers.get("Retry-After", "") if e.headers else ""
                if retry_after.isdigit():  # the HTTP-date form is rare; backoff covers it
                    wait = float(retry_after)
            else:
                return FetchResult(e.code, None, url, error=f"HTTP {e.code}")
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            last_error = repr(e)
        if attempt < retries - 1:
            time.sleep(wait)
    return FetchResult(None, None, url, error=last_error)


def find_gaps(days: Iterable[date], max_gap_days: int) -> list[dict]:
    """Return gaps between consecutive dates that are longer than max_gap_days."""
    ordered = sorted(set(days))
    gaps = []
    for prev, nxt in zip(ordered, ordered[1:]):
        delta = (nxt - prev).days
        if delta > max_gap_days:
            gaps.append({"after": prev.isoformat(), "before": nxt.isoformat(), "days": delta})
    return gaps


def summarize_dates(days: Iterable[date]) -> dict:
    ordered = sorted(set(days))
    if not ordered:
        return {"first": None, "last": None, "count": 0}
    return {"first": ordered[0].isoformat(), "last": ordered[-1].isoformat(), "count": len(ordered)}


def new_result(source: str) -> dict:
    return {"source": source, "status": "ok", "summary": {}, "checks": [], "notes": []}


def add_check(result: dict, name: str, passed: bool, detail: str = "") -> None:
    result["checks"].append({"name": name, "passed": passed, "detail": detail})
    if not passed:
        result["status"] = "failed"
