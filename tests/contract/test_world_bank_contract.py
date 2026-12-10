"""Contract tests: real World Bank responses parse; breaking changes fail loudly."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from egp_pipeline.contracts.world_bank import WorldBankApiError, parse_page

FIXTURES = Path(__file__).parent.parent / "fixtures" / "world_bank"
REAL = ["SP.POP.TOTL.json", "FP.CPI.TOTL.ZG.json"]


def load(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", REAL)
def test_real_fixture_parses(name: str) -> None:
    meta, records = parse_page(load(name))

    assert meta.page == 1
    assert records
    assert records[0].indicator_code == name.removesuffix(".json")
    assert records[0].year >= 2000


@pytest.mark.parametrize("name", REAL)
def test_extra_unknown_fields_are_ignored(name: str) -> None:
    payload = load(name)
    payload[0]["brand_new"] = 1
    payload[1][0]["brand_new"] = {"x": 1}

    parse_page(payload)


def test_renamed_observation_field_raises() -> None:
    payload = load("SP.POP.TOTL.json")
    payload[1][0]["dat"] = payload[1][0].pop("date")

    with pytest.raises(ValidationError):
        parse_page(payload)


def test_wrong_value_type_raises() -> None:
    payload = copy.deepcopy(load("SP.POP.TOTL.json"))
    payload[1][0]["value"] = "lots"

    with pytest.raises(ValidationError):
        parse_page(payload)


def test_renamed_meta_field_raises() -> None:
    payload = load("SP.POP.TOTL.json")
    payload[0]["pages_"] = payload[0].pop("pages")

    with pytest.raises(ValidationError):
        parse_page(payload)


def test_error_payload_raises_api_error() -> None:
    with pytest.raises(WorldBankApiError, match="Invalid value"):
        parse_page(load("error.json"))


def test_null_observations_give_no_records() -> None:
    _, records = parse_page(load("null_observations.json"))

    assert records == []
