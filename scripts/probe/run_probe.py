"""Phase 0 data probe runner.

Calls every source probe against the real APIs and writes:
  docs/phase0/coverage.json  (full machine-readable results)
  docs/phase0/coverage.md    (human-readable report)

Run from the project root:  python -m scripts.probe.run_probe
Standard library only; needs Python 3.10+ and internet access.
"""
from __future__ import annotations

import json
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from scripts.probe import currency_api, frankfurter, gold, world_bank

PROBES: dict[str, Callable[..., dict]] = {
    "frankfurter": frankfurter.probe,
    "currency_api": currency_api.probe,
    "gold": gold.probe,
    "world_bank": world_bank.probe,
}

DEFAULT_OUT = Path(__file__).resolve().parents[2] / "docs" / "phase0"


def run_all(probes: dict[str, Callable[..., dict]]) -> dict:
    """Run each probe; a crash in one probe is recorded and does not stop the others."""
    results = {}
    for name, fn in probes.items():
        print(f"[probe] {name} ...", flush=True)
        try:
            results[name] = fn()
        except Exception as e:  # report, don't stop
            results[name] = {"source": name, "status": "crashed", "summary": {}, "checks": [],
                             "notes": [f"probe crashed: {e!r}", traceback.format_exc()]}
        print(f"[probe] {name}: {results[name]['status']}", flush=True)
    return results


def exit_code(results: dict) -> int:
    return 0 if all(r.get("status") == "ok" for r in results.values()) else 1


def _markdown(results: dict, generated_at: str) -> str:
    lines = ["# Phase 0 data coverage report", "", f"Generated: {generated_at}", ""]
    lines += ["| Source | Status | Checks passed |", "|---|---|---|"]
    for name, r in results.items():
        checks = r.get("checks", [])
        passed = sum(1 for c in checks if c.get("passed"))
        lines.append(f"| {name} | {r.get('status')} | {passed}/{len(checks)} |")
    for name, r in results.items():
        lines += ["", f"## {name}", "", "### Checks", ""]
        for c in r.get("checks", []):
            mark = "PASS" if c.get("passed") else "FAIL"
            detail = f" ({c['detail']})" if c.get("detail") else ""
            lines.append(f"- **{mark}** {c.get('name')}{detail}")
        lines += ["", "### Summary", "", "```json", json.dumps(r.get("summary", {}), indent=2, default=str), "```"]
        if r.get("notes"):
            lines += ["", "### Notes", ""] + [f"- {n}" for n in r["notes"]]
    return "\n".join(lines) + "\n"


def write_reports(results: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload = {"generated_at": generated_at, "results": results}
    # newline="\n": LF on every OS, matching .gitattributes, so pre-commit never rewrites the reports.
    (out_dir / "coverage.json").write_text(json.dumps(payload, indent=2, default=str) + "\n",
                                           encoding="utf-8", newline="\n")
    (out_dir / "coverage.md").write_text(_markdown(results, generated_at), encoding="utf-8", newline="\n")


def main() -> int:
    results = run_all(PROBES)
    write_reports(results, DEFAULT_OUT)
    print(f"[probe] reports written to {DEFAULT_OUT}")
    return exit_code(results)


if __name__ == "__main__":
    sys.exit(main())
