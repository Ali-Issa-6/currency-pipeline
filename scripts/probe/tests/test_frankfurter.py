"""Tests for the Frankfurter probe. A fake fetcher replaces the network."""
import unittest
from datetime import date
from unittest import mock
from urllib.parse import urlparse, parse_qs

from scripts.probe import common, frankfurter

QUOTES = ["USD", "EUR", "GBP", "SAR", "AED", "CNY"]


def make_fetcher(days_by_year=None, quotes=QUOTES, fail_rates=False, providers=None):
    """Build a fake fetcher. Returns (fetcher, list_of_urls_seen).

    days_by_year: {year: [date, ...]}; one row per day per quote (v2 list shape).
    """
    seen = []

    def fetch(url):
        seen.append(url)
        if "/v2/providers" in url:
            if providers is None:
                return common.FetchResult(404, None, url, error="HTTP 404")
            return common.FetchResult(200, providers, url)
        if fail_rates:
            return common.FetchResult(None, None, url, error="boom")
        q = parse_qs(urlparse(url).query)
        year = int(q["from"][0][:4])
        rows = []
        for d in (days_by_year or {}).get(year, []):
            for i, cur in enumerate(quotes):
                rows.append({"date": d.isoformat(), "base": "EGP", "quote": cur,
                             "rate": 0.02 * (i + 1)})
        return common.FetchResult(200, rows, url)

    return fetch, seen


def check(result, name):
    return next(c for c in result["checks"] if c["name"] == name)


class ParseTests(unittest.TestCase):
    def test_list_shape(self):
        data = [{"date": "2024-01-02", "base": "EGP", "quote": "USD", "rate": 0.032,
                 "providers": [{"key": "ECB"}]}]
        rows, shape = frankfurter.parse_rates(data)
        self.assertEqual(shape, "list")
        self.assertEqual(rows[0]["quote"], "USD")
        self.assertEqual(rows[0]["date"], date(2024, 1, 2))
        self.assertEqual(rows[0]["rate"], 0.032)
        self.assertEqual(rows[0]["provider"], "ECB")

    def test_v1_shape(self):
        data = {"base": "EGP", "rates": {"2024-01-02": {"USD": 0.032, "EUR": 0.029}}}
        rows, shape = frankfurter.parse_rates(data)
        self.assertEqual(shape, "v1")
        self.assertEqual(sorted(r["quote"] for r in rows), ["EUR", "USD"])

    def test_garbage(self):
        rows, shape = frankfurter.parse_rates({"message": "nope"})
        self.assertEqual(rows, [])
        self.assertEqual(shape, "unknown")


class ProbeTests(unittest.TestCase):
    TODAY = date(2024, 3, 8)

    def setUp(self):
        patcher = mock.patch.object(frankfurter, "PAUSE_SECONDS", 0)  # keep the suite fast
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_pauses_between_yearly_calls(self):
        fetch, _ = make_fetcher()
        sleeps = []
        with mock.patch.object(frankfurter, "PAUSE_SECONDS", 1.5), \
                mock.patch.object(frankfurter.time, "sleep", sleeps.append):
            frankfurter.probe(fetch, self.TODAY)
        self.assertEqual(sleeps, [1.5] * (2024 - 1994))  # between 31 calls, not before the first

    def test_one_failed_year_fails_reachable_check(self):
        good, _ = make_fetcher({1999: [date(1999, 1, 4)], 2024: [date(2024, 3, 8)]})

        def fetch(url):
            if "from=2016-01-01" in url:
                return common.FetchResult(None, None, url, error="HTTP 429")
            return good(url)

        r = frankfurter.probe(fetch, self.TODAY)
        c = check(r, "range endpoint reachable")
        self.assertFalse(c["passed"])
        self.assertIn("30/31", c["detail"])
        self.assertEqual(r["status"], "failed")

    def test_yearly_chunk_urls(self):
        fetch, seen = make_fetcher()
        frankfurter.probe(fetch, self.TODAY)
        rate_urls = [u for u in seen if "/v2/rates" in u]
        self.assertEqual(len(rate_urls), 2024 - 1994 + 1)
        self.assertEqual(
            rate_urls[0],
            "https://api.frankfurter.dev/v2/rates?from=1994-01-01&to=1994-12-31"
            "&base=EGP&quotes=USD,EUR,GBP,SAR,AED,CNY")
        self.assertIn("from=2000-01-01&to=2000-12-31", rate_urls[6])
        # The last chunk stops at today, not at year end.
        self.assertIn("from=2024-01-01&to=2024-03-08", rate_urls[-1])

    def test_summary_and_checks_pass(self):
        days = {1999: [date(1999, 1, 4), date(1999, 1, 5)],
                2024: [date(2024, 3, 5), date(2024, 3, 7), date(2024, 3, 8)]}
        fetch, _ = make_fetcher(days)
        r = frankfurter.probe(fetch, self.TODAY)
        self.assertEqual(r["source"], "frankfurter")
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["summary"]["overall_first"], "1999-01-04")
        self.assertEqual(r["summary"]["overall_last"], "2024-03-08")
        usd = r["summary"]["quotes"]["USD"]
        self.assertEqual(usd["count"], 5)
        self.assertEqual(r["summary"]["failed_calls"], 0)
        self.assertEqual(r["summary"]["yearly_calls"], 31)
        for name in ["range endpoint reachable", "EGP history starts by 2000-01-01",
                     "data is recent", "all 6 quotes present"]:
            self.assertTrue(check(r, name)["passed"], name)
        sample = r["summary"]["sample_egp_per_usd"]
        self.assertAlmostEqual(sample["2024-03-05"]["usd_per_egp"], 0.02)
        self.assertAlmostEqual(sample["2024-03-05"]["egp_per_usd"], 50.0)
        self.assertAlmostEqual(sample["latest"]["egp_per_usd"], 50.0)

    def test_gap_detection(self):
        days = {1999: [date(1999, 1, 4), date(1999, 3, 1)], 2024: [date(2024, 3, 8)]}
        fetch, _ = make_fetcher(days)
        r = frankfurter.probe(fetch, self.TODAY)
        usd = r["summary"]["quotes"]["USD"]
        self.assertEqual(usd["gap_count"], 2)
        self.assertEqual(usd["gaps"][0]["after"], "1999-03-01")  # largest first
        self.assertLessEqual(len(usd["gaps"]), 20)

    def test_network_failure_does_not_raise(self):
        fetch, _ = make_fetcher(fail_rates=True)
        r = frankfurter.probe(fetch, self.TODAY)
        self.assertEqual(r["status"], "failed")
        self.assertFalse(check(r, "range endpoint reachable")["passed"])
        self.assertEqual(r["summary"]["failed_calls"], 31)

    def test_fetcher_raising_is_contained(self):
        def fetch(url):
            raise RuntimeError("unexpected")
        r = frankfurter.probe(fetch, self.TODAY)
        self.assertEqual(r["status"], "failed")

    def test_missing_quote_fails(self):
        fetch, _ = make_fetcher({2024: [date(2024, 3, 8)]}, quotes=QUOTES[:5])
        r = frankfurter.probe(fetch, self.TODAY)
        c = check(r, "all 6 quotes present")
        self.assertFalse(c["passed"])
        self.assertIn("CNY", c["detail"])

    def test_recent_uses_injected_today(self):
        fetch, _ = make_fetcher({2024: [date(2024, 3, 8)]})
        self.assertTrue(check(frankfurter.probe(fetch, date(2024, 3, 12)), "data is recent")["passed"])
        fetch, _ = make_fetcher({2024: [date(2024, 3, 8)]})
        self.assertFalse(check(frankfurter.probe(fetch, date(2024, 3, 20)), "data is recent")["passed"])

    def test_providers_mentioning_egp(self):
        provs = [{"key": "CBE", "name": "Central Bank of Egypt", "currencies": ["EGP", "USD"]},
                 {"key": "ECB", "name": "ECB", "currencies": ["USD"]}]
        fetch, _ = make_fetcher({2024: [date(2024, 3, 8)]}, providers=provs)
        r = frankfurter.probe(fetch, self.TODAY)
        self.assertEqual(r["summary"]["providers_with_egp"], ["CBE"])

    def test_providers_failure_is_only_a_note(self):
        fetch, _ = make_fetcher({1999: [date(1999, 1, 4)], 2024: [date(2024, 3, 8)]}, providers=None)
        r = frankfurter.probe(fetch, self.TODAY)
        self.assertEqual(r["status"], "ok")
        self.assertTrue(any("providers" in n for n in r["notes"]))


if __name__ == "__main__":
    unittest.main()
