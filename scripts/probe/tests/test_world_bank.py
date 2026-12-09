"""Tests for the World Bank probe. No real network: a fake fetcher is injected."""
import unittest
from datetime import date

from scripts.probe import common, world_bank


def row(year, value, code="NY.GDP.MKTP.CD", name="GDP (current US$)"):
    """Build one observation shaped like the real API."""
    return {"indicator": {"id": code, "value": name}, "country": {"id": "EG", "value": "Egypt"},
            "countryiso3code": "EGY", "date": str(year), "value": value,
            "unit": "", "obs_status": "", "decimal": 1}


def page(rows, page_no=1, pages=1, lastupdated="2025-07-01"):
    """Build a whole 2-element API response."""
    meta = {"page": page_no, "pages": pages, "per_page": 200, "total": len(rows),
            "lastupdated": lastupdated}
    return [meta, rows]


def make_fetcher(responses, calls=None):
    """responses: function(url) -> JSON data, or None to simulate network failure."""
    def fetch(url):
        if calls is not None:
            calls.append(url)
        data = responses(url)
        if data is None:
            return common.FetchResult(None, None, url, error="boom")
        return common.FetchResult(200, data, url)
    return fetch


def full_rows(code, first=1990, last=2024):
    return [row(y, float(y), code) for y in range(last, first - 1, -1)]  # API is newest-first


def good_responses(url):
    code = url.split("/indicator/")[1].split("?")[0]
    return page(full_rows(code))


class WorldBankTests(unittest.TestCase):
    def test_normal_parse(self):
        result = world_bank.probe(make_fetcher(good_responses), today=date(2026, 1, 1))
        self.assertEqual(result["source"], "world_bank")
        self.assertEqual(result["status"], "ok")
        s = result["summary"]["NY.GDP.MKTP.CD"]
        self.assertEqual(s["name"], "GDP (current US$)")
        self.assertEqual((s["first_year"], s["last_year"], s["count"]), (1990, 2024, 35))
        self.assertEqual(s["null_years"], [])
        self.assertEqual(s["lastupdated"], "2025-07-01")
        self.assertEqual(s["values"], {"2016": 2016.0, "2017": 2017.0, "2023": 2023.0, "2024": 2024.0})
        for code in world_bank.INDICATORS:
            self.assertIn(code, result["summary"])
        names = [c["name"] for c in result["checks"]]
        self.assertIn("NY.GDP.MKTP.CD reachable", names)
        self.assertIn("PA.NUS.FCRF covers 1994", names)
        self.assertIn("SP.POP.TOTL recent", names)

    def test_error_message_response(self):
        err = [{"message": [{"id": "120", "key": "Invalid value", "value": "The provided parameter value is not valid"}]}]
        result = world_bank.probe(make_fetcher(lambda url: err), today=date(2026, 1, 1))
        self.assertEqual(result["status"], "failed")
        check = [c for c in result["checks"] if c["name"] == "NY.GDP.MKTP.CD reachable"][0]
        self.assertFalse(check["passed"])
        self.assertIn("Invalid value", check["detail"])

    def test_pagination_two_pages(self):
        calls = []

        def responses(url):
            code = url.split("/indicator/")[1].split("?")[0]
            if "&page=2" in url:
                return page([row(1990, 1.0, code), row(1991, 2.0, code)], 2, 2)
            return page([row(2024, 3.0, code), row(2023, 4.0, code)], 1, 2)

        result = world_bank.probe(make_fetcher(responses, calls), today=date(2026, 1, 1))
        s = result["summary"]["NY.GDP.MKTP.CD"]
        self.assertEqual(s["count"], 4)
        self.assertEqual((s["first_year"], s["last_year"]), (1990, 2024))
        self.assertTrue(any("&page=2" in u for u in calls))

    def test_null_values(self):
        def responses(url):
            code = url.split("/indicator/")[1].split("?")[0]
            rows = [row(2024, 5.0, code), row(2023, None, code), row(2022, 4.0, code),
                    row(1994, 1.0, code), row(1993, None, code)]
            return page(rows)

        result = world_bank.probe(make_fetcher(responses), today=date(2026, 1, 1))
        s = result["summary"]["NY.GDP.MKTP.CD"]
        self.assertEqual(s["count"], 3)
        self.assertEqual((s["first_year"], s["last_year"]), (1994, 2024))
        self.assertIn(2023, s["null_years"])
        self.assertNotIn(1993, s["null_years"])  # outside the first..last range
        self.assertNotIn("2023", s["values"])  # null is not a value

    def test_network_failure_does_not_raise(self):
        result = world_bank.probe(make_fetcher(lambda url: None), today=date(2026, 1, 1))
        self.assertEqual(result["status"], "failed")
        reach = [c for c in result["checks"] if c["name"].endswith("reachable")]
        self.assertEqual(len(reach), len(world_bank.INDICATORS))
        self.assertTrue(all(not c["passed"] for c in reach))

    def test_fetcher_that_raises_is_contained(self):
        def fetch(url):
            raise RuntimeError("unexpected")
        result = world_bank.probe(fetch, today=date(2026, 1, 1))
        self.assertEqual(result["status"], "failed")

    def test_recent_check_uses_injected_today(self):
        # Data ends in 2024. today=2026 -> 2024 >= 2024 passes; today=2027 -> fails.
        def recent(today):
            r = world_bank.probe(make_fetcher(good_responses), today=today)
            return [c for c in r["checks"] if c["name"] == "NY.GDP.MKTP.CD recent"][0]["passed"]
        self.assertTrue(recent(date(2026, 6, 1)))
        self.assertFalse(recent(date(2027, 6, 1)))

    def test_covers_1994_fails_when_data_starts_later(self):
        def responses(url):
            code = url.split("/indicator/")[1].split("?")[0]
            return page(full_rows(code, first=1995))
        r = world_bank.probe(make_fetcher(responses), today=date(2026, 1, 1))
        c = [c for c in r["checks"] if c["name"] == "SP.POP.TOTL covers 1994"][0]
        self.assertFalse(c["passed"])


if __name__ == "__main__":
    unittest.main()
