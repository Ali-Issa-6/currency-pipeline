"""Tests for the shared probe helpers. Run: python -m unittest discover -s scripts/probe/tests -t ."""
import email.message
import io
import unittest
import urllib.error
from datetime import date
from unittest import mock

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


def http_error(code, retry_after=None):
    headers = email.message.Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError("u", code, "err", headers, None)


class FakeResponse(io.BytesIO):
    status = 200


class FetchJsonRetryTest(unittest.TestCase):
    def run_fetch(self, outcomes, retries=3):
        """Each outcome is an exception to raise or a body to return. Returns (result, sleeps)."""
        sleeps = []

        def urlopen(req, timeout):
            outcome = outcomes.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return FakeResponse(outcome)

        with mock.patch.object(common.urllib.request, "urlopen", urlopen), \
                mock.patch.object(common.time, "sleep", sleeps.append):
            result = common.fetch_json("https://example.test/x", retries=retries)
        return result, sleeps

    def test_429_waits_as_long_as_retry_after_says(self):
        result, sleeps = self.run_fetch([http_error(429, "7"), b'{"a": 1}'])
        self.assertTrue(result.ok)
        self.assertEqual(sleeps, [7.0])

    def test_429_without_retry_after_uses_backoff(self):
        result, sleeps = self.run_fetch([http_error(429), b'{"a": 1}'])
        self.assertTrue(result.ok)
        self.assertEqual(sleeps, [1.0])

    def test_no_sleep_after_the_last_attempt(self):
        result, sleeps = self.run_fetch([http_error(500)] * 3)
        self.assertEqual(result.error, "HTTP 500")
        self.assertEqual(len(sleeps), 2)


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
