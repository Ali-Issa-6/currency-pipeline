"""Contract tests: real Frankfurter payloads parse, and drift in the API is caught."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from egp_pipeline.contracts.frankfurter import FrankfurterRate, parse_rates

FIXTURES = Path(__file__).parent.parent / "fixtures" / "frankfurter"
REAL = ["rates_2024_01.json", "rates_2016_11.json"]


def load(name: str) -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return data


@pytest.mark.parametrize("name", REAL)
def test_real_fixture_parses(name: str) -> None:
    raw = load(name)
    rates = parse_rates(raw)

    assert len(rates) == len(raw) > 0
    assert all(isinstance(r, FrankfurterRate) and r.base == "EGP" for r in rates)


def test_empty_list_parses() -> None:
    assert parse_rates(load("empty.json")) == []


def test_renamed_field_raises() -> None:
    raw = copy.deepcopy(load(REAL[0]))
    raw[0]["price"] = raw[0].pop("rate")

    with pytest.raises(ValidationError):
        parse_rates(raw)


def test_wrong_type_raises() -> None:
    raw = copy.deepcopy(load(REAL[0]))
    raw[0]["rate"] = "abc"

    with pytest.raises(ValidationError):
        parse_rates(raw)


@pytest.mark.parametrize("bad", [0, -0.5])
def test_non_positive_rate_raises(bad: float) -> None:
    raw = copy.deepcopy(load(REAL[0]))
    raw[0]["rate"] = bad

    with pytest.raises(ValidationError):
        parse_rates(raw)


def test_non_list_payload_raises() -> None:
    with pytest.raises(ValidationError):
        parse_rates({"rates": {}})


def test_extra_field_is_ignored() -> None:
    raw = copy.deepcopy(load(REAL[0]))
    raw[0]["providers"] = ["ECB"]

    assert parse_rates(raw)[0] == parse_rates(load(REAL[0]))[0]
