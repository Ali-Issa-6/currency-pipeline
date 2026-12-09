"""Tests for the shared probe helpers. Run: python -m unittest discover -s scripts/probe/tests -t ."""
import unittest
from datetime import date

from scripts.probe import common


class FindGapsTest(unittest.TestCase):
    def test_no_gaps_when_consecutive(self):
        days = [date(2024, 1, 1), date(2024, 1, 2), date(2024, 1, 3)]
        self.assertEqual(common.find_gaps(days, max_gap_days=1), [])

    def test_reports_gap_longer_than_allowed(self):
        days = [date(2024, 1, 1), date(2024, 1, 10)]
        gaps = common.find_gaps(days, max_gap_days=4)
        self.assertEqual(gaps, [{"after": "2024-01-01", "before": "2024-01-10", "days": 9}])

    def test_weekend_gap_allowed_with_threshold(self):
        days = [date(2024, 1, 5), date(2024, 1, 8)]  # Fri -> Mon
        self.assertEqual(common.find_gaps(days, max_gap_days=4), [])

    def test_unsorted_and_duplicate_input(self):
        days = [date(2024, 1, 10), date(2024, 1, 1), date(2024, 1, 1)]
        self.assertEqual(len(common.find_gaps(days, max_gap_days=4)), 1)


class SummarizeDatesTest(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(common.summarize_dates([]), {"first": None, "last": None, "count": 0})

    def test_basic(self):
        s = common.summarize_dates([date(2020, 5, 1), date(2019, 1, 1), date(2019, 1, 1)])
        self.assertEqual(s, {"first": "2019-01-01", "last": "2020-05-01", "count": 2})


class FetchResultTest(unittest.TestCase):
    def test_ok_property(self):
        self.assertTrue(common.FetchResult(200, {"a": 1}, "u").ok)
        self.assertFalse(common.FetchResult(404, None, "u").ok)
        self.assertFalse(common.FetchResult(None, None, "u", error="timeout").ok)


class ResultShapeTest(unittest.TestCase):
    def test_new_result_has_standard_keys(self):
        r = common.new_result("x")
        self.assertEqual(set(r), {"source", "status", "summary", "checks", "notes"})
        self.assertEqual(r["status"], "ok")

    def test_add_check_failure_marks_result_failed(self):
        r = common.new_result("x")
        common.add_check(r, "thing", passed=False, detail="bad")
        self.assertEqual(r["status"], "failed")
        self.assertEqual(r["checks"][0], {"name": "thing", "passed": False, "detail": "bad"})


if __name__ == "__main__":
    unittest.main()
