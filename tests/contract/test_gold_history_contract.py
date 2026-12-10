"""Contract tests: the real gold history shape parses; drift in required fields fails loudly."""

import copy
import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from egp_pipeline.contracts.gold_history import GoldPrice, GoldPriceRow

FIXTURE = Path(__file__).parent.parent / "fixtures" / "gold_history" / "latest_trimmed.json"
ROWS = TypeAdapter(list[GoldPriceRow])


@pytest.fixture
def payload() -> list[dict[str, Any]]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def test_real_fixture_parses(payload: list[dict[str, Any]]) -> None:
    rows = ROWS.validate_python(payload)

    assert len(rows) == len(payload)
    assert rows[-1].date == date.fromisoformat(payload[-1]["date"])


@pytest.mark.parametrize(
    ("field", "value"),
    [("price", "n/a"), ("date", "not-a-date"), ("price", None)],
)
def test_wrong_type_raises(payload: list[dict[str, Any]], field: str, value: object) -> None:
    mutated = copy.deepcopy(payload)
    mutated[0][field] = value

    with pytest.raises(ValidationError):
        ROWS.validate_python(mutated)


@pytest.mark.parametrize("field", ["date", "price", "source"])
def test_renamed_required_field_raises(payload: list[dict[str, Any]], field: str) -> None:
    mutated = copy.deepcopy(payload)
    mutated[0][field + "_renamed"] = mutated[0].pop(field)

    with pytest.raises(ValidationError):
        ROWS.validate_python(mutated)


def test_extra_field_is_ignored(payload: list[dict[str, Any]]) -> None:
    payload[0]["unit"] = "oz"

    assert len(ROWS.validate_python(payload)) == len(payload)


@pytest.mark.parametrize("price", [0, -1.5])
def test_non_positive_record_price_raises(price: float) -> None:
    with pytest.raises(ValidationError):
        GoldPrice(month=date(1994, 1, 1), usd_per_troy_oz=price)
