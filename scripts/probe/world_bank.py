"""Phase 0 probe: World Bank Indicators API v2 (no API key needed).

For each indicator we download every yearly value for Egypt and report what
history exists, where the holes are, and whether the data is recent.

Docs: https://datahelpdesk.worldbank.org/knowledgebase/articles/889392
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from scripts.probe import common

# Indicator code -> short human label (the API's own name is used in the summary).
INDICATORS = {
    "NY.GDP.MKTP.CD": "GDP, current USD",
    "FP.CPI.TOTL.ZG": "CPI inflation, annual %",
    "FP.CPI.TOTL": "CPI index (2010=100)",
    "SL.UEM.TOTL.ZS": "Unemployment %, ILO estimate",
    "SP.POP.TOTL": "Population",
    "PA.NUS.FCRF": "Official exchange rate, LCU per USD (yearly average)",
}

URL = "https://api.worldbank.org/v2/country/EGY/indicator/{code}?format=json&per_page=200"
SPOT_YEARS = (2016, 2017, 2023, 2024)  # years whose values we echo in the summary
MAX_PAGES = 20  # safety stop so a weird response can never loop forever


def _error_text(data) -> Optional[str]:
    """Return a message if `data` is the API's error shape, else None.

    Errors arrive with HTTP 200 as: [{"message": [{"id", "key", "value"}]}]
    """
    if isinstance(data, list) and len(data) == 1 and isinstance(data[0], dict) and "message" in data[0]:
        msgs = data[0]["message"] or []
        return "; ".join(f"{m.get('key')}: {m.get('value')}" for m in msgs if isinstance(m, dict)) or "API error"
    return None


def _fetch_all(code: str, fetch: common.Fetcher):
    """Download all pages for one indicator.

    Returns (rows, lastupdated, error). `error` is None on success.
    """
    rows: list = []
    lastupdated = None
    page_no = 1
    pages = 1
    while page_no <= pages and page_no <= MAX_PAGES:
        url = URL.format(code=code)
        if page_no > 1:
            url += f"&page={page_no}"
        try:
            res = fetch(url)
        except Exception as e:  # a fetcher should not raise, but never crash the probe
            return rows, lastupdated, f"fetch raised {e!r}"
        if not res.ok:
            return rows, lastupdated, res.error or f"HTTP {res.status}"
        data = res.data
        api_err = _error_text(data)
        if api_err:
            return rows, lastupdated, api_err
        # Expected shape: [ {meta}, [observations] ]
        if not (isinstance(data, list) and len(data) == 2 and isinstance(data[0], dict)):
            return rows, lastupdated, "unexpected response shape"
        meta, observations = data
        lastupdated = meta.get("lastupdated", lastupdated)
        pages = int(meta.get("pages") or 1)
        rows.extend(observations or [])  # "null" data comes back as None
        page_no += 1
    return rows, lastupdated, None


def _summarize(rows: list, lastupdated) -> dict:
    """Turn raw observation rows into the per-indicator summary."""
    name = None
    by_year: dict[int, Optional[float]] = {}
    for r in rows:
        name = name or (r.get("indicator") or {}).get("value")
        try:
            by_year[int(r["date"])] = r.get("value")
        except (KeyError, ValueError, TypeError):
            continue  # skip rows with a missing or non-year date
    present = sorted(y for y, v in by_year.items() if v is not None)
    first = present[0] if present else None
    last = present[-1] if present else None
    # Years the API lists as null, but only those between first and last real values.
    null_years = sorted(y for y, v in by_year.items()
                        if v is None and first is not None and first < y < last)
    values = {str(y): by_year[y] for y in SPOT_YEARS if by_year.get(y) is not None}
    return {"name": name, "first_year": first, "last_year": last, "count": len(present),
            "null_years": null_years, "lastupdated": lastupdated, "values": values}


def probe(fetch: common.Fetcher = common.fetch_json, today: Optional[date] = None) -> dict:
    """Probe every indicator. Never raises on network errors."""
    today = today or date.today()
    result = common.new_result("world_bank")
    for code in INDICATORS:
        rows, lastupdated, error = _fetch_all(code, fetch)
        if error:
            common.add_check(result, f"{code} reachable", False, error)
            result["summary"][code] = {"error": error}
            continue
        common.add_check(result, f"{code} reachable", True, f"{len(rows)} rows")
        s = _summarize(rows, lastupdated)
        result["summary"][code] = s
        # Covers 1994 (the year of the earlier Egyptian pound regime data we care about).
        first, last = s["first_year"], s["last_year"]
        common.add_check(result, f"{code} covers 1994", first is not None and first <= 1994,
                         f"first non-null year: {first}")
        common.add_check(result, f"{code} recent", last is not None and last >= today.year - 2,
                         f"last non-null year: {last}, today: {today.year}")
    result["notes"].append("Errors from this API come back as HTTP 200 with a 'message' array; handled.")
    return result
