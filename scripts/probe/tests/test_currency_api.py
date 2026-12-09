"""Tests for scripts/probe/currency_api.py. No real network: we inject a fake fetcher."""
import re
import unittest
from datetime import date

from scripts.probe import common, currency_api

TODAY = date(2024, 6, 30)
CUTOFF = date(2020, 11, 5)  # first date the fake API has data for


class FakeApi:
    """Pretends to be the currency API. Records every URL requested."""

    def __init__(self, cutoff=CUTOFF, primary_down=False, assets=("usd", "xau", "xag", "btc", "eth"),
                 all_down=False, missing_days=()):
        self.cutoff = cutoff
        self.primary_down = primary_down
        self.assets = assets
        self.all_down = all_down
        self.missing_days = set(missing_days)
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        if self.all_down:
            return common.FetchResult(None, None, url, error="network down")
        if self.primary_down and "jsdelivr" in url:
            return common.FetchResult(None, None, url, error="timeout")
        m = re.search(r"(\d{4}-\d{2}-\d{2})", url)
        if m:
            d = date.fromisoformat(m.group(1))
            if d < self.cutoff or d in self.missing_days:
                return common.FetchResult(404, None, url, error="HTTP 404")
            stamp = m.group(1)
        else:  # "@latest"
            stamp = TODAY.isoformat()
        rates = {a: 0.5 for a in self.assets}
        rates["usd"] = 0.02
        rates = {k: v for k, v in rates.items() if k in self.assets}
        return common.FetchResult(200, {"date": stamp, "egp": rates}, url)


def check(result, name):
    return next(c for c in result["checks"] if c["name"] == name)


class ProbeTests(unittest.TestCase):
    def test_binary_search_finds_cutoff(self):
        api = FakeApi()
        r = currency_api.probe(api, TODAY)
        self.assertEqual(r["summary"]["first_available_date"], CUTOFF.isoformat())
        self.assertTrue(check(r, "first available date found")["passed"])

    def test_happy_path_summary_and_checks(self):
        r = currency_api.probe(FakeApi(), TODAY)
        self.assertEqual(r["source"], "currency_api")
        self.assertEqual(r["status"], "ok")
        s = r["summary"]
        self.assertEqual(s["latest_date"], TODAY.isoformat())
        self.assertIn("xau", s["assets_present_latest"])
        self.assertAlmostEqual(s["implied_egp_per_unit"]["usd"], 50.0)
        self.assertAlmostEqual(s["implied_egp_per_unit"]["btc"], 2.0)
        self.assertEqual(s["sample_missing_count"], 0)
        self.assertEqual(s["asset_first_sampled_date"]["xau"], CUTOFF.replace(day=15).isoformat())
        for name in ("latest file reachable", "xau present", "btc present",
                     "first available date found", "sample coverage >= 95%"):
            self.assertTrue(check(r, name)["passed"], name)

    def test_fallback_url_used_when_primary_fails(self):
        api = FakeApi(primary_down=True)
        r = currency_api.probe(api, TODAY)
        self.assertTrue(any("pages.dev" in u for u in api.calls))
        self.assertEqual(r["summary"]["first_available_date"], CUTOFF.isoformat())
        self.assertTrue(check(r, "latest file reachable")["passed"])

    def test_missing_assets_fail_right_checks(self):
        r = currency_api.probe(FakeApi(assets=("usd", "xag", "eth")), TODAY)
        self.assertFalse(check(r, "xau present")["passed"])
        self.assertFalse(check(r, "btc present")["passed"])
        self.assertTrue(check(r, "latest file reachable")["passed"])
        self.assertEqual(r["status"], "failed")

    def test_network_failure_does_not_raise(self):
        r = currency_api.probe(FakeApi(all_down=True), TODAY)
        self.assertFalse(check(r, "latest file reachable")["passed"])
        self.assertFalse(check(r, "first available date found")["passed"])
        self.assertEqual(r["status"], "failed")

    def test_fetcher_raising_does_not_propagate(self):
        def boom(url):
            raise RuntimeError("kaboom")
        r = currency_api.probe(boom, TODAY)
        self.assertEqual(r["status"], "failed")

    def test_call_budget_respected(self):
        api = FakeApi(missing_days=[date(2022, 1, 1)])
        currency_api.probe(api, TODAY)
        limit = 1 + currency_api.MAX_SEARCH_CALLS + currency_api.MAX_SAMPLE_CALLS
        self.assertLessEqual(len(api.calls), limit)
        self.assertLessEqual(len(api.calls), 1 + 30 + 120)

    def test_missing_sample_dates_reported(self):
        gone = date(2022, 1, 15)
        r = currency_api.probe(FakeApi(missing_days=[gone]), TODAY)
        self.assertGreaterEqual(r["summary"]["sample_missing_count"], 1)
        self.assertIn("2022-01-15", r["summary"]["sample_missing_dates"])
        self.assertTrue(check(r, "sample coverage >= 95%")["passed"])

    def test_low_coverage_fails_check(self):
        gaps = [date(y, m, d) for y in range(2021, 2025) for m in range(1, 13) for d in (1, 15)]
        r = currency_api.probe(FakeApi(missing_days=gaps), TODAY)
        self.assertFalse(check(r, "sample coverage >= 95%")["passed"])


if __name__ == "__main__":
    unittest.main()
