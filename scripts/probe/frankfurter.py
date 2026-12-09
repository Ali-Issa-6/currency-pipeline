"""Phase 0 probe for the Frankfurter API (v2): EGP history, coverage and gaps.

Response shape (confirmed from https://api.frankfurter.dev/v2/openapi.json):
GET /v2/rates returns a JSON LIST of objects:
    {"date": "2024-01-02", "base": "EGP", "quote": "USD", "rate": 0.032}
An optional "providers" list appears only with expand=providers. The parser
also accepts the older v1 shape {"base":..., "rates": {date: {quote: rate}}}.
"""
from __future__ import annotations

import time
from collections import defaultdict
from datetime import date, timedelta
from typing import Optional

from scripts.probe import common

BASE_URL = "https://api.frankfurter.dev/v2"
QUOTES = ["USD", "EUR", "GBP", "SAR", "AED", "CNY"]
START_YEAR = 1994
MAX_GAP_DAYS = 5
MAX_GAPS_LISTED = 20
PAUSE_SECONDS = 2.0  # between yearly calls: back-to-back calls get HTTP 429
# Dates where the EGP floated, to eyeball the rate direction.
SAMPLE_DATES = ["2016-11-02", "2016-11-04", "2024-03-05", "2024-03-07"]


def parse_rates(data) -> tuple[list[dict], str]:
    """Turn a response body into rows [{date, quote, rate, provider}] plus the shape name."""
    rows: list[dict] = []
    if isinstance(data, list):  # v2 shape
        for item in data:
            try:
                provider = None
                provs = item.get("providers")
                if provs and isinstance(provs, list) and isinstance(provs[0], dict):
                    provider = provs[0].get("key")
                provider = provider or item.get("provider") or item.get("source")
                rows.append({"date": date.fromisoformat(item["date"]), "quote": item["quote"],
                             "rate": float(item["rate"]), "provider": provider})
            except (KeyError, TypeError, ValueError, AttributeError):
                continue  # skip malformed rows
        return rows, "list"
    if isinstance(data, dict) and isinstance(data.get("rates"), dict):  # v1 shape
        for day, quotes in data["rates"].items():
            try:
                d = date.fromisoformat(day)
                for quote, rate in quotes.items():
                    rows.append({"date": d, "quote": quote, "rate": float(rate), "provider": None})
            except (TypeError, ValueError, AttributeError):
                continue
        return rows, "v1"
    return rows, "unknown"


def _rates_url(year: int, today: date) -> str:
    """One calendar-year chunk; the current year stops at today."""
    end = min(date(year, 12, 31), today)
    return (f"{BASE_URL}/rates?from={year}-01-01&to={end.isoformat()}"
            f"&base=EGP&quotes={','.join(QUOTES)}")


def _sample(rates_by_date: dict, key: str) -> Optional[dict]:
    """USD per 1 EGP and its inverse (EGP per USD) for one date."""
    rate = rates_by_date.get(key)
    if not rate:
        return None
    return {"usd_per_egp": rate, "egp_per_usd": 1 / rate}


def probe(fetch: common.Fetcher = common.fetch_json, today: date | None = None) -> dict:
    today = today or date.today()
    result = common.new_result("frankfurter")
    dates_by_quote: dict[str, set] = defaultdict(set)
    usd_rate_by_date: dict[str, float] = {}
    shapes, providers_seen = set(), set()
    calls = failed = 0

    # 1. Yearly range calls. Failures are counted, never raised.
    for year in range(START_YEAR, today.year + 1):
        if calls:
            time.sleep(PAUSE_SECONDS)
        calls += 1
        try:
            res = fetch(_rates_url(year, today))
        except Exception as exc:  # a fetcher should not raise, but be safe
            failed += 1
            result["notes"].append(f"{year}: fetcher raised {exc!r}")
            continue
        if not res.ok:
            failed += 1
            result["notes"].append(f"{year}: {res.error or res.status}")
            continue
        rows, shape = parse_rates(res.data)
        shapes.add(shape)
        for row in rows:
            dates_by_quote[row["quote"]].add(row["date"])
            if row["quote"] == "USD":
                usd_rate_by_date[row["date"].isoformat()] = row["rate"]
            if row["provider"]:
                providers_seen.add(row["provider"])

    # 2. Per-quote summary with gaps (largest first, capped).
    quotes_summary = {}
    for quote in QUOTES:
        days = dates_by_quote.get(quote, set())
        info = common.summarize_dates(days)
        gaps = sorted(common.find_gaps(days, MAX_GAP_DAYS), key=lambda g: g["days"], reverse=True)
        info["gap_count"] = len(gaps)
        info["gaps"] = gaps[:MAX_GAPS_LISTED]
        quotes_summary[quote] = info
    all_days = set().union(*dates_by_quote.values()) if dates_by_quote else set()
    overall = common.summarize_dates(all_days)

    # 3. Direction samples: base=EGP means rate = quote units per 1 EGP.
    samples = {}
    if usd_rate_by_date:
        latest_key = max(usd_rate_by_date)
        samples["latest"] = {"date": latest_key, **_sample(usd_rate_by_date, latest_key)}
    for key in SAMPLE_DATES:
        s = _sample(usd_rate_by_date, key)
        if s:
            samples[key] = s

    result["summary"] = {
        "overall_first": overall["first"], "overall_last": overall["last"],
        "yearly_calls": calls, "failed_calls": failed,
        "quotes": quotes_summary, "sample_egp_per_usd": samples,
        "provider_values_in_rows": sorted(providers_seen),
    }
    if shapes:
        result["notes"].append(f"response shape seen: {', '.join(sorted(shapes))}")

    # 4. Providers endpoint: informational only.
    try:
        pres = fetch(f"{BASE_URL}/providers")
        if pres.ok and isinstance(pres.data, list):
            egp = [p.get("key") for p in pres.data
                   if isinstance(p, dict) and "EGP" in (p.get("currencies") or [])]
            result["summary"]["providers_with_egp"] = egp
        else:
            result["notes"].append(f"providers endpoint unavailable: {pres.error or pres.status}")
    except Exception as exc:
        result["notes"].append(f"providers endpoint error: {exc!r}")

    # 5. Checks.
    common.add_check(result, "range endpoint reachable", failed == 0,
                     f"{calls - failed}/{calls} yearly calls succeeded")
    first = overall["first"]
    common.add_check(result, "EGP history starts by 2000-01-01",
                     any(q["first"] and q["first"] <= "2000-01-01" for q in quotes_summary.values()),
                     f"overall first date: {first}")
    last = overall["last"]
    recent = bool(last) and (today - date.fromisoformat(last)) <= timedelta(days=7)
    common.add_check(result, "data is recent", recent, f"last date: {last}, today: {today}")
    missing = [q for q in QUOTES if quotes_summary[q]["count"] == 0]
    common.add_check(result, "all 6 quotes present", not missing,
                     f"missing: {', '.join(missing)}" if missing else "all present")
    return result
