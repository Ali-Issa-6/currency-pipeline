import json
import tempfile
import unittest
from pathlib import Path

from scripts.probe import run_probe


def ok_probe(**_):
    return {"source": "ok_src", "status": "ok", "summary": {"first": "1994-01-03"},
            "checks": [{"name": "reachable", "passed": True, "detail": ""}], "notes": ["hello"]}


def boom_probe(**_):
    raise RuntimeError("kaboom")


class RunAllTest(unittest.TestCase):
    def test_collects_results_and_survives_a_crashing_probe(self):
        results = run_probe.run_all({"ok_src": ok_probe, "bad_src": boom_probe})
        self.assertEqual(results["ok_src"]["status"], "ok")
        self.assertEqual(results["bad_src"]["status"], "crashed")
        self.assertIn("kaboom", results["bad_src"]["notes"][0])

    def test_writes_json_and_markdown(self):
        results = run_probe.run_all({"ok_src": ok_probe})
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            run_probe.write_reports(results, out)
            data = json.loads((out / "coverage.json").read_text(encoding="utf-8"))
            self.assertEqual(data["results"]["ok_src"]["summary"]["first"], "1994-01-03")
            md = (out / "coverage.md").read_text(encoding="utf-8")
            self.assertIn("ok_src", md)
            self.assertIn("reachable", md)
            self.assertIn("hello", md)

    def test_reports_use_lf_and_end_with_newline(self):
        results = run_probe.run_all({"ok_src": ok_probe})
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            run_probe.write_reports(results, out)
            for name in ("coverage.json", "coverage.md"):
                raw = (out / name).read_bytes()
                self.assertNotIn(b"\r\n", raw, name)
                self.assertTrue(raw.endswith(b"\n"), name)

    def test_exit_code_reflects_failures(self):
        self.assertEqual(run_probe.exit_code({"a": {"status": "ok"}}), 0)
        self.assertEqual(run_probe.exit_code({"a": {"status": "failed"}}), 1)
        self.assertEqual(run_probe.exit_code({"a": {"status": "crashed"}}), 1)


if __name__ == "__main__":
    unittest.main()
