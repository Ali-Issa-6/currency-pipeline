"""Contract for the Frankfurter v2 ``/rates`` response: a list of one-quote rate rows."""

import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


class FrankfurterRate(BaseModel):
    """One rate: how many ``quote`` units one ``base`` unit buys on ``date``."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    date: datetime.date
    base: str
    quote: str
    rate: float = Field(gt=0)


_ADAPTER = TypeAdapter(list[FrankfurterRate])


def parse_rates(payload: Any) -> list[FrankfurterRate]:
    """Validate a ``/rates`` payload; raises ``pydantic.ValidationError`` on any drift."""
    return _ADAPTER.validate_python(payload)
