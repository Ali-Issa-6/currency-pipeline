"""Contract for World Bank Indicators API v2 responses (``[meta, observations]``)."""

import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, TypeAdapter


class WorldBankApiError(Exception):
    """The API answered HTTP 200 with its error shape instead of data."""


class WorldBankMeta(BaseModel):
    """Paging info from the first element of a response."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    page: int
    pages: int
    lastupdated: datetime.date | None = None


class WorldBankObservation(BaseModel):
    """One yearly value of one indicator."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    indicator_code: str
    year: int
    value: float | None


class _Indicator(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str


class _RawObservation(BaseModel):
    model_config = ConfigDict(extra="ignore")

    indicator: _Indicator
    date: int
    value: float | None


class _ErrorMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    key: str
    value: str


class _ErrorBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    message: list[_ErrorMessage]


_ERRORS = TypeAdapter(list[_ErrorBody])
_OBSERVATIONS = TypeAdapter(list[_RawObservation] | None)


def parse_page(payload: Any) -> tuple[WorldBankMeta, list[WorldBankObservation]]:
    """Validate one response page; raise ``WorldBankApiError`` for the API's error shape."""
    if isinstance(payload, list) and len(payload) == 1 and "message" in (payload[0] or {}):
        messages = _ERRORS.validate_python(payload)[0].message
        raise WorldBankApiError("; ".join(f"{m.key}: {m.value}" for m in messages))
    if not (isinstance(payload, list) and len(payload) == 2):
        raise ValueError(f"unexpected World Bank payload shape: {str(payload)[:200]}")
    meta = WorldBankMeta.model_validate(payload[0])
    raw = _OBSERVATIONS.validate_python(payload[1]) or []
    return meta, [
        WorldBankObservation(indicator_code=r.indicator.id, year=r.date, value=r.value) for r in raw
    ]
