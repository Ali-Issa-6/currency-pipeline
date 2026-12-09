"""Phase 0 probe: fawazahmed0 exchange-api (free, no key, one JSON file per date).

URL formats (from https://github.com/fawazahmed0/exchange-api):
  primary : https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{date}/v1/currencies/egp.json
  fallback: https://{date}.currency-api.pages.dev/v1/currencies/egp.json
  {date} is YYYY-MM-DD or the word "latest". The README does not say how far back
  history goes, so this probe finds out with a binary search.

The file looks like {"date": "2024-03-06", "egp": {"usd": 0.0203, ...}}, where each
number is "units of that asset per 1 EGP". So EGP per unit = 1 / number.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from scripts.probe import common

PRIMARY = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{d}/v1/currencies/egp.json"
FALLBACK = "https://{d}.currency-api.pages.dev/v1/currencies/egp.json"
ASSETS = ("xau", "xag", "btc", "eth")      # assets we care about
IMPLIED = ("usd", "xau", "btc")            # assets we convert to EGP per unit
SEARCH_START = date(2018, 1, 1)
MAX_SEARCH_CALLS = 30    # budget for the binary search (about 12 steps x up to 2 URLs)
MAX_SAMPLE_CALLS = 120   # budget for the coverage sample
MAX_LISTED_MISSING = 30


class Budget:
    """Wraps the fetcher: counts calls, refuses once the limit is hit, never raises."""

    def __init__(self, fetch: common.Fetcher, limit: int):
        self.fetch, self.limit, self.used = fetch, limit, 0

    @property
    def exhausted(self) -> bool:
        return self.used >= self.limit

    def get(self, url: str) -> Optional[common.FetchResult]:
        if self.exhausted:
            return None
        self.used += 1
        try:
            return self.fetch(url)
        except Exception as e:  # a broken fetcher must not crash the probe
            return common.FetchResult(None, None, url, error=repr(e))


def get_rates(budget: Budget, tag: str) -> Optional[dict]:
    """Fetch egp.json for a date (or "latest"): primary URL first, then the fallback.

    Returns {"date": ..., "rates": {...}} or None if neither URL gave a valid file.
    """
    for template in (PRIMARY, FALLBACK):
        res = budget.get(template.format(d=tag))
        if res is None:
            return None  # out of budget
        data = res.data
        if res.ok and isinstance(data, dict) and isinstance(data.get("egp"), dict):
            return {"date": data.get("date"), "rates": data["egp"]}
    return None


def find_first_date(budget: Budget, hi: date) -> Optional[date]:
    """Binary search for the earliest date with a file (assumes availability is monotonic)."""
    lo = SEARCH_START
    while lo < hi:
        mid = lo + timedelta(days=(hi - lo).days // 2)
        if get_rates(budget, mid.isoformat()) is not None:
            hi = mid          # exists: the first date is mid or earlier
        else:
            lo = mid + timedelta(days=1)      # missing: the first date is after mid
        if budget.exhausted:
            return None
    # Confirm the final candidate really exists (guards against nothing found at all).
    return lo if get_rates(budget, lo.isoformat()) is not None else None


def sample_dates(first: date, last: date) -> list[date]:
    """The 1st and 15th of every month between first and last, thinned evenly to <= 120."""
    days, y, m = [], first.year, first.month
    while date(y, m, 1) <= last:
        for dom in (1, 15):
            d = date(y, m, dom)
            if first <= d <= last:
                days.append(d)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    if len(days) > MAX_SAMPLE_CALLS:
        step = len(days) / MAX_SAMPLE_CALLS
        days = [days[int(i * step)] for i in range(MAX_SAMPLE_CALLS)]
    return days


def probe(fetch: common.Fetcher = common.fetch_json, today: date | None = None) -> dict:
    today = today or date.today()
    result = common.new_result("currency_api")
    summary = result["summary"]
    notes = result["notes"]
    search = Budget(fetch, MAX_SEARCH_CALLS)
    sample = Budget(fetch, MAX_SAMPLE_CALLS)
    latest_budget = Budget(fetch, 2)

    # 1. Latest file ---------------------------------------------------------
    latest = get_rates(latest_budget, "latest")
    rates = latest["rates"] if latest else {}
    present = [a for a in ASSETS if a in rates]
    summary["latest_date"] = latest["date"] if latest else None
    summary["assets_present_latest"] = present
    summary["total_codes_latest"] = len(rates)
    summary["implied_egp_per_unit"] = {
        a: 1 / rates[a] for a in IMPLIED if isinstance(rates.get(a), (int, float)) and rates[a]
    }
    common.add_check(result, "latest file reachable", latest is not None,
                     f"{len(rates)} codes" if latest else "neither URL returned a valid file")
    common.add_check(result, "xau present", "xau" in rates)
    common.add_check(result, "btc present", "btc" in rates)

    # 2. First available date ------------------------------------------------
    hi = today
    if latest and latest["date"]:
        try:
            hi = min(today, date.fromisoformat(latest["date"]))
        except ValueError:
            pass
    first = find_first_date(search, hi)
    summary["first_available_date"] = first.isoformat() if first else None
    common.add_check(result, "first available date found", first is not None,
                     first.isoformat() if first else "search found nothing (or budget ran out)")

    # 3. Coverage sample -----------------------------------------------------
    missing, first_seen, asset_missing = [], {}, {a: 0 for a in ASSETS}
    days = sample_dates(first, hi) if first else []
    checked = 0
    for d in days:
        got = get_rates(sample, d.isoformat())
        if got is None and sample.exhausted:
            notes.append("Sample stopped early: call budget exhausted.")
            break
        checked += 1
        if got is None:
            missing.append(d.isoformat())
            continue
        for a in ASSETS:
            if a in got["rates"]:
                first_seen.setdefault(a, d.isoformat())
            else:
                asset_missing[a] += 1

    # 4. Summary ---------------------------------------------------------------
    summary["sample_size"] = checked
    summary["sample_missing_count"] = len(missing)
    summary["sample_missing_dates"] = missing[:MAX_LISTED_MISSING]
    summary["asset_first_sampled_date"] = {a: first_seen.get(a) for a in ASSETS}
    summary["calls_made"] = latest_budget.used + search.used + sample.used
    coverage = (checked - len(missing)) / checked if checked else 0.0
    summary["sample_coverage"] = round(coverage, 4)
    common.add_check(result, "sample coverage >= 95%", checked > 0 and coverage >= 0.95,
                     f"{coverage:.1%} of {checked} sampled dates")
    if len(missing) > MAX_LISTED_MISSING:
        notes.append(f"{len(missing)} missing dates; only first {MAX_LISTED_MISSING} listed.")
    return result
