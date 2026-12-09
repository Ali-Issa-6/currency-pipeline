"""Probe for the freegoldapi.com gold price history (USD per troy ounce).

The pipeline needs gold in USD back to 1994 so it can compute gold in EGP
(gold_usd x USD/EGP) for dates before the daily currency data begins.

Assumed shape (confirmed on https://freegoldapi.com): a bare JSON array of
{"date": "YYYY-MM-DD", "price": number, "source": "..."}. We also accept an
object wrapping the list, e.g. {"data": [...]}, just in case.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from scripts.probe import common

URL = "https://freegoldapi.com/data/latest.json"
START_YEAR = 1994
SAMPLE_DATES = ["2016-11-01", "2024-03-01"]
MAX_STALE_DAYS = 45


def extract_rows(data) -> list:
    """Return the list of row dicts from a bare list or a wrapped object."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        # Take the first value that is a list (e.g. "data", "rows", "prices").
        for value in data.values():
            if isinstance(value, list):
                return value
    return []


def parse_rows(raw: list) -> list:
    """Turn raw dicts into (date, price, source) tuples, skipping malformed rows."""
    parsed = []
    for row in raw:
        try:
            d = datetime.strptime(str(row["date"])[:10], "%Y-%m-%d").date()
            price = float(row["price"])
        except (KeyError, TypeError, ValueError):
            continue
        parsed.append((d, price, str(row.get("source", "unknown"))))
    return parsed


def classify_year(count: int) -> str:
    """Name the grain of a year from how many rows it has."""
    if count >= 200:
        return "daily"
    if 10 <= count <= 13:
        return "monthly"
    if 1 <= count <= 2:
        return "annual"
    if count == 0:
        return "none"
    return "other"


def collapse_ranges(grains: dict) -> list:
    """Merge consecutive years that share a grain into from/to ranges."""
    ranges: list = []
    for year in sorted(grains):
        grain = grains[year]
        last = ranges[-1] if ranges else None
        if last and last["grain"] == grain and last["to_year"] == year - 1:
            last["to_year"] = year
        else:
            ranges.append({"from_year": year, "to_year": year, "grain": grain})
    return ranges


def price_on_or_before(rows: list, target: date) -> Optional[dict]:
    """Closest row on or before the target date, or None."""
    candidates = [r for r in rows if r[0] <= target]
    if not candidates:
        return None
    d, price, source = max(candidates, key=lambda r: r[0])
    return {"date": d.isoformat(), "price": price, "source": source}


def probe(fetch: common.Fetcher = common.fetch_json, today: Optional[date] = None) -> dict:
    today = today or date.today()
    result = common.new_result("gold")
    result["notes"].append(
        "Assumed shape: bare array of {date, price, source}; wrapped objects are also tolerated. "
        "Older rows may be priced in other currencies (source names hint at this).")
    result["notes"].append(
        "Backup source: World Bank Pink Sheet (monthly commodity prices xlsx). Not probed here.")

    # --- fetch (never raise) ---
    try:
        resp = fetch(URL)
    except Exception as e:  # a fetcher should not raise, but be safe
        resp = common.FetchResult(None, None, URL, error=repr(e))

    raw = extract_rows(resp.data) if resp.ok else []
    rows = parse_rows(raw)
    reachable = resp.ok and len(rows) > 0
    common.add_check(result, "endpoint reachable", reachable,
                     f"status={resp.status} error={resp.error} rows={len(rows)}")
    if not reachable:
        return result

    # --- overall + per-source stats ---
    summary = result["summary"]
    dates = [r[0] for r in rows]
    summary["total_rows"] = len(rows)
    summary["first_date"] = min(dates).isoformat()
    summary["last_date"] = max(dates).isoformat()
    by_source: dict = {}
    for d, _, src in rows:
        by_source.setdefault(src, []).append(d)
    summary["rows_by_source"] = {
        src: {"count": len(ds), "first": min(ds).isoformat(), "last": max(ds).isoformat()}
        for src, ds in sorted(by_source.items())
    }

    # --- grain by year ---
    counts: dict = {}
    for d in dates:
        counts[d.year] = counts.get(d.year, 0) + 1
    grains = {}
    for year in range(START_YEAR, today.year + 1):
        n = counts.get(year, 0)
        grain = classify_year(n)
        # The current year is only partly elapsed, so judge it by pace:
        # at least half of the days so far having a row counts as daily.
        if year == today.year and grain != "daily" and n >= 20 and n >= 0.5 * today.timetuple().tm_yday:
            grain = "daily"
        grains[year] = grain
    summary["grain_by_period"] = collapse_ranges(grains)

    # first_daily_date: start of the unbroken run of daily years that reaches today.
    first_daily_year = None
    for year in range(today.year, START_YEAR - 1, -1):
        if grains[year] != "daily":
            break
        first_daily_year = year
    if first_daily_year is None:
        summary["first_daily_date"] = None
    else:
        summary["first_daily_date"] = min(d for d in dates if d.year == first_daily_year).isoformat()

    # --- sample prices ---
    summary["sample_prices"] = {s: price_on_or_before(rows, date.fromisoformat(s)) for s in SAMPLE_DATES}

    # --- checks ---
    last_full_year = today.year - 1
    missing = [y for y in range(START_YEAR, last_full_year + 1) if counts.get(y, 0) == 0]
    has_early = any(y <= START_YEAR for y in counts)
    common.add_check(result, "covers 1994 onward", has_early and not missing,
                     f"has row in <=1994: {has_early}; years missing: {missing}")
    bad = sum(1 for r in rows if r[1] <= 0)
    common.add_check(result, "prices positive", bad == 0, f"{bad} non-positive prices")
    age = (today - max(dates)).days
    common.add_check(result, "data is recent", age <= MAX_STALE_DAYS,
                     f"last date {max(dates).isoformat()} is {age} days before {today.isoformat()}")
    return result
