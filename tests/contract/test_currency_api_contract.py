"""Contract tests: the recorded currency-api file parses; breaking changes are caught."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from egp_pipeline.contracts.currency_api import ASSETS, CurrencyApiFile, parse_file

FIXTURES = Path(__file__).parents[1] / "fixtures" / "currency_api"


def _load(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", sorted(p.name for p in FIXTURES.glob("egp_*.json")))
def test_every_fixture_parses(name: str) -> None:
    assert CurrencyApiFile.model_validate(_load(name)).egp
    assert {r.asset for r in parse_file(_load(name))} <= set(ASSETS)


def test_real_fixture_has_all_assets_in_upper_case() -> None:
    rates = parse_file(_load("egp_2024-03-06.json"))

    assert [r.asset for r in rates] == ["XAU", "XAG", "BTC", "ETH"]
    assert all(r.units_per_egp > 0 for r in rates)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.__setitem__("rates", d.pop("egp")),
        lambda d: d.__setitem__("date", "not-a-date"),
        lambda d: d["egp"].__setitem__("xau", "lots"),
        lambda d: d["egp"].__setitem__("xau", 0),
        lambda d: d["egp"].__setitem__("btc", -1.0),
    ],
    ids=["renamed-egp", "bad-date", "wrong-type", "zero-rate", "negative-rate"],
)
def test_breaking_change_raises(mutate: Any) -> None:
    payload = copy.deepcopy(_load("egp_2024-03-06.json"))
    mutate(payload)

    with pytest.raises(ValidationError):
        parse_file(payload)


def test_unknown_extra_field_is_ignored() -> None:
    payload = _load("egp_2024-03-06.json")
    payload["new_field"] = 1

    assert len(parse_file(payload)) == 4
