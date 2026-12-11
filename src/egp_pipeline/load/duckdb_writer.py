"""Load validated records into ``raw.*`` tables, one writer for a DuckDB file and MotherDuck.

The target is a DuckDB connection string: a file path for local dev and CI, or ``md:egp``
for MotherDuck (which reads ``MOTHERDUCK_TOKEN`` from the environment).

Each record belongs to a partition (a date, a month or an indicator code). A write deletes
every partition present in the response and inserts the new rows in one transaction, so a
rerun replaces exactly that slice and a failure leaves the previous rows untouched.
"""

import datetime as dt
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
from pydantic import BaseModel

from egp_pipeline.sources.base import SourceResponse

SCHEMA = "raw"
_META_COLUMNS = (
    ("_source", "VARCHAR NOT NULL"),
    ("_partition_key", "VARCHAR NOT NULL"),
    ("_ingested_at", "TIMESTAMPTZ NOT NULL"),
    ("_request_url", "VARCHAR NOT NULL"),
    ("_payload_hash", "VARCHAR NOT NULL"),
)


@dataclass(frozen=True)
class RawTable:
    """A raw table: its source, its data columns (name, DuckDB type) and its partition field."""

    source: str
    name: str
    columns: tuple[tuple[str, str], ...]
    partition_column: str


FRANKFURTER_RATES = RawTable(
    source="frankfurter",
    name="frankfurter_rates",
    columns=(
        ("date", "DATE NOT NULL"),
        ("base", "VARCHAR NOT NULL"),
        ("quote", "VARCHAR NOT NULL"),
        ("rate", "DOUBLE NOT NULL"),
    ),
    partition_column="date",
)
CURRENCY_API_RATES = RawTable(
    source="currency_api",
    name="currency_api_rates",
    columns=(
        ("date", "DATE NOT NULL"),
        ("asset", "VARCHAR NOT NULL"),
        ("units_per_egp", "DOUBLE NOT NULL"),
    ),
    partition_column="date",
)
GOLD_HISTORY_MONTHLY = RawTable(
    source="gold_history",
    name="gold_history_monthly",
    columns=(("month", "DATE NOT NULL"), ("usd_per_troy_oz", "DOUBLE NOT NULL")),
    partition_column="month",
)
WORLD_BANK_INDICATORS = RawTable(
    source="world_bank",
    name="world_bank_indicators",
    columns=(
        ("indicator_code", "VARCHAR NOT NULL"),
        ("year", "INTEGER NOT NULL"),
        ("value", "DOUBLE"),  # the API reports years with no data as null
    ),
    partition_column="indicator_code",
)


def connect(target: str) -> duckdb.DuckDBPyConnection:
    """Open the warehouse (a file path or ``md:<database>``) and make sure ``raw`` exists."""
    if not target.startswith("md:") and target != ":memory:":
        Path(target).parent.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(target)
    conn.execute("SET TimeZone = 'UTC'")  # same timestamps on every machine and in Airflow
    conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
    return conn


def _payload_hash(payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _partition_key(value: Any) -> str:
    return value.isoformat() if isinstance(value, dt.date) else str(value)


def write_response[T: BaseModel](
    conn: duckdb.DuckDBPyConnection,
    table: RawTable,
    response: SourceResponse[T],
    *,
    ingested_at: dt.datetime | None = None,
) -> int:
    """Replace the response's partitions in ``table`` with its records; return rows written."""
    columns = [*table.columns, *_META_COLUMNS]
    qualified = f"{SCHEMA}.{table.name}"
    conn.execute(
        f"CREATE TABLE IF NOT EXISTS {qualified} ({', '.join(f'{n} {t}' for n, t in columns)})"
    )
    if not response.records:
        return 0

    keys = [_partition_key(getattr(r, table.partition_column)) for r in response.records]
    data = [[getattr(r, name) for r in response.records] for name, _ in table.columns]
    # one columnar INSERT (lists zipped by UNNEST) instead of a round trip per row to MotherDuck
    select = ", ".join(["UNNEST(?)"] * len(table.columns) + ["?", "UNNEST(?)", "?", "?", "?"])
    params = [
        *data,
        table.source,
        keys,
        ingested_at or dt.datetime.now(dt.UTC),
        response.url,
        _payload_hash(response.payload),
    ]

    conn.begin()
    try:
        # table and column names are code constants (identifiers can't be bound); values are
        delete = f"DELETE FROM {qualified} WHERE _partition_key IN (SELECT UNNEST(?))"  # noqa: S608
        conn.execute(delete, [keys])
        conn.execute(
            f"INSERT INTO {qualified} ({', '.join(n for n, _ in columns)}) SELECT {select}",
            params,
        )
    except duckdb.Error:
        conn.rollback()
        raise
    conn.commit()
    return len(response.records)
