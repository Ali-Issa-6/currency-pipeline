"""Tests for the gold probe. No network: a fake fetcher returns canned data."""
import unittest
from datetime import date, timedelta

from scripts.probe import common, gold

TODAY = date(2026, 12, 9)


def make_rows():
    """Build fake data: annual until 1993, monthly 1994-2015, daily 2016 onward."""
    rows = []
    for y in range(1990, 1994):
        rows.append({"date": f"{y}-01-01", "price": 400.0, "source": "annual"})
    for y in range(1994, 2016):
        for m in range(1, 13):
            rows.append({"date": f"{y}-{m:02d}-01", "price": 500.0 + y - 1994, "source": "worldbank"})
    d = date(2016, 1, 1)
    while d <= TODAY - timedelta(days=3):
        rows.append({"date": d.isoformat(), "price": 1000.0 + (d.year - 2016), "source": "yahoo"})
        d += timedelta(days=1)
    return rows


def fake(data, status=200, error=None):
    return lambda url: common.FetchResult(status, data, url, error=error)


def check(result, name):
    return next(c for c in result["checks"] if c["name"] == name)


class CollapseTests(unittest.TestCase):
    def test_classify_year(self):
        self.assertEqual(gold.classify_year(250), "daily")
        self.assertEqual(gold.classify_year(12), "monthly")
        self.assertEqual(gold.classify_year(10), "monthly")
        self.assertEqual(gold.classify_year(1), "annual")
        self.assertEqual(gold.classify_year(2), "annual")
        self.assertEqual(gold.classify_year(5), "other")
        self.assertEqual(gold.classify_year(0), "none")

    def test_collapse_ranges(self):
        grains = {1994: "monthly", 1995: "monthly", 1996: "daily", 1997: "daily", 1998: "monthly"}
        self.assertEqual(gold.collapse_ranges(grains), [
            {"from_year": 1994, "to_year": 1995, "grain": "monthly"},
            {"from_year": 1996, "to_year": 1997, "grain": "daily"},
            {"from_year": 1998, "to_year": 1998, "grain": "monthly"},
        ])


class ProbeTests(unittest.TestCase):
    def test_bare_list(self):
        r = gold.probe(fake(make_rows()), today=TODAY)
        self.assertEqual(r["source"], "gold")
        self.assertEqual(r["status"], "ok", r["checks"])
        s = r["summary"]
        self.assertEqual(s["first_date"], "1990-01-01")
        self.assertEqual(s["grain_by_period"], [
            {"from_year": 1994, "to_year": 2015, "grain": "monthly"},
            {"from_year": 2016, "to_year": 2026, "grain": "daily"},
        ])
        self.assertEqual(s["first_daily_date"], "2016-01-01")
        self.assertEqual(s["rows_by_source"]["yahoo"]["first"], "2016-01-01")
        self.assertEqual(s["sample_prices"]["2016-11-01"]["price"], 1000.0)
        self.assertTrue(any("Pink Sheet" in n for n in r["notes"]))

    def test_wrapped_shape(self):
        r = gold.probe(fake({"data": make_rows()}), today=TODAY)
        self.assertEqual(r["status"], "ok", r["checks"])
        self.assertEqual(r["summary"]["total_rows"], len(make_rows()))

    def test_missing_year_fails_coverage(self):
        rows = [x for x in make_rows() if not x["date"].startswith("2005")]
        r = gold.probe(fake(rows), today=TODAY)
        self.assertFalse(check(r, "covers 1994 onward")["passed"])
        self.assertEqual(r["status"], "failed")

    def test_negative_price_fails(self):
        rows = make_rows() + [{"date": "2000-06-15", "price": -1, "source": "x"}]
        r = gold.probe(fake(rows), today=TODAY)
        self.assertFalse(check(r, "prices positive")["passed"])

    def test_network_failure_does_not_raise(self):
        r = gold.probe(fake(None, status=None, error="boom"), today=TODAY)
        self.assertFalse(check(r, "endpoint reachable")["passed"])
        self.assertEqual(r["status"], "failed")

    def test_fetcher_exception_does_not_raise(self):
        def bad(url):
            raise RuntimeError("x")
        r = gold.probe(bad, today=TODAY)
        self.assertFalse(check(r, "endpoint reachable")["passed"])

    def test_garbage_shape_does_not_raise(self):
        r = gold.probe(fake({"oops": 1}), today=TODAY)
        self.assertEqual(r["status"], "failed")

    def test_recent_uses_injected_today(self):
        rows = make_rows()
        self.assertTrue(check(gold.probe(fake(rows), today=TODAY), "data is recent")["passed"])
        later = TODAY + timedelta(days=100)
        self.assertFalse(check(gold.probe(fake(rows), today=later), "data is recent")["passed"])


if __name__ == "__main__":
    unittest.main()
