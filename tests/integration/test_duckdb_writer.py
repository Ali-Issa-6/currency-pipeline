"""Tests for the raw-table writer against a real DuckDB file (and, opt-in, MotherDuck)."""

import datetime as dt
import hashlib
import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import duckdb
import pytest
from pydantic import BaseModel

from egp_pipeline.contracts.currency_api import CurrencyApiRate
from egp_pipeline.contracts.frankfurter import FrankfurterRate
from egp_pipeline.contracts.gold_history import GoldPrice
from egp_pipeline.contracts.world_bank import WorldBankObservation
from egp_pipeline.load.duckdb_writer import (
    CURRENCY_API_RATES,
    FRANKFURTER_RATES,
    GOLD_HISTORY_MONTHLY,
    WORLD_BANK_INDICATORS,
    RawTable,
    connect,
    write_response,
)
from egp_pipeline.sources.base import SourceResponse

URL = "https://api.frankfurter.dev/v2/rates?from=2024-01-02&to=2024-01-03"
DATA_COLUMNS = "date, base, quote, rate"
META_COLUMNS = "_source, _partition_key, _request_url, _payload_hash"


def _rate(day: str, quote: str, rate: float) -> FrankfurterRate:
    return FrankfurterRate(date=dt.date.fromisoformat(day), base="EGP", quote=quote, rate=rate)


def _response(*records: FrankfurterRate) -> SourceResponse[FrankfurterRate]:
    payload = [r.model_dump(mode="json") for r in records]
    return SourceResponse(url=URL, payload=payload, records=list(records))


def _rows(conn: duckdb.DuckDBPyConnection, columns: str = f"{DATA_COLUMNS}, {META_COLUMNS}") -> Any:
    return conn.execute(f"SELECT {columns} FROM raw.frankfurter_rates ORDER BY ALL").fetchall()


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    con = connect(str(tmp_path / "warehouse" / "egp.duckdb"))
    yield con
    con.close()


def test_connect_creates_the_file_folder_and_raw_schema(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "egp.duckdb"

    with connect(str(target)) as con:
        schemas = {r[0] for r in con.execute("SELECT schema_name FROM duckdb_schemas()").fetchall()}

    assert target.is_file()
    assert "raw" in schemas


def test_write_fills_data_and_metadata_columns(conn: duckdb.DuckDBPyConnection) -> None:
    response = _response(_rate("2024-01-02", "USD", 0.0324))
    at = dt.datetime(2026, 12, 11, 6, 0, tzinfo=dt.UTC)

    assert write_response(conn, FRANKFURTER_RATES, response, ingested_at=at) == 1

    canonical = json.dumps(response.payload, sort_keys=True, separators=(",", ":"))
    assert conn.execute(
        f"SELECT {DATA_COLUMNS}, {META_COLUMNS}, _ingested_at FROM raw.frankfurter_rates"
    ).fetchall() == [
        (
            dt.date(2024, 1, 2),
            "EGP",
            "USD",
            0.0324,
            "frankfurter",
            "2024-01-02",
            URL,
            hashlib.sha256(canonical.encode()).hexdigest(),
            at,
        )
    ]


def test_loading_the_same_response_twice_gives_identical_rows(
    conn: duckdb.DuckDBPyConnection,
) -> None:
    response = _response(
        _rate("2024-01-02", "USD", 0.0324),
        _rate("2024-01-02", "EUR", 0.0295),
        _rate("2024-01-03", "USD", 0.0323),
    )

    write_response(conn, FRANKFURTER_RATES, response)
    first = _rows(conn)
    write_response(conn, FRANKFURTER_RATES, response)

    assert len(first) == 3
    assert _rows(conn) == first


def test_reload_replaces_only_the_partitions_it_contains(conn: duckdb.DuckDBPyConnection) -> None:
    write_response(
        conn,
        FRANKFURTER_RATES,
        _response(_rate("2024-01-02", "USD", 1.0), _rate("2024-01-03", "USD", 2.0)),
    )

    write_response(
        conn,
        FRANKFURTER_RATES,
        _response(_rate("2024-01-03", "USD", 2.5), _rate("2024-01-04", "USD", 3.0)),
    )

    assert _rows(conn, "date, rate") == [
        (dt.date(2024, 1, 2), 1.0),
        (dt.date(2024, 1, 3), 2.5),
        (dt.date(2024, 1, 4), 3.0),
    ]


def test_failed_load_rolls_back_and_keeps_the_old_partition(
    conn: duckdb.DuckDBPyConnection,
) -> None:
    write_response(conn, FRANKFURTER_RATES, _response(_rate("2024-01-02", "USD", 1.0)))
    before = _rows(conn)
    broken = FrankfurterRate.model_construct(
        date=dt.date(2024, 1, 2), base="EGP", quote="USD", rate=None
    )

    with pytest.raises(duckdb.ConstraintException):
        write_response(conn, FRANKFURTER_RATES, _response(broken))

    assert _rows(conn) == before


def test_empty_response_creates_the_table_and_writes_nothing(
    conn: duckdb.DuckDBPyConnection,
) -> None:
    assert write_response(conn, FRANKFURTER_RATES, _response()) == 0

    assert _rows(conn) == []


@pytest.mark.parametrize(
    ("table", "record", "partition"),
    [
        (
            CURRENCY_API_RATES,
            CurrencyApiRate(date=dt.date(2024, 3, 6), asset="XAU", units_per_egp=9.6e-6),
            "2024-03-06",
        ),
        (
            GOLD_HISTORY_MONTHLY,
            GoldPrice(month=dt.date(2024, 2, 1), usd_per_troy_oz=2023.5),
            "2024-02-01",
        ),
        (
            WORLD_BANK_INDICATORS,
            WorldBankObservation(indicator_code="SP.POP.TOTL", year=2025, value=None),
            "SP.POP.TOTL",
        ),
    ],
)
def test_every_raw_table_takes_its_record_type(
    conn: duckdb.DuckDBPyConnection, table: RawTable, record: BaseModel, partition: str
) -> None:
    response = SourceResponse(url="https://x.test", payload={}, records=[record])

    assert write_response(conn, table, response) == 1

    columns = ", ".join(name for name, _ in table.columns)
    row = conn.execute(
        f"SELECT {columns}, _source, _partition_key FROM raw.{table.name}"
    ).fetchone()
    assert row == (*record.model_dump().values(), table.source, partition)


def test_world_bank_reload_drops_years_no_longer_returned(
    conn: duckdb.DuckDBPyConnection,
) -> None:
    def obs(year: int) -> WorldBankObservation:
        return WorldBankObservation(indicator_code="SP.POP.TOTL", year=year, value=1.0)

    write_response(conn, WORLD_BANK_INDICATORS, SourceResponse("u", [], [obs(2023), obs(2024)]))
    write_response(conn, WORLD_BANK_INDICATORS, SourceResponse("u", [], [obs(2024)]))

    assert conn.execute("SELECT year FROM raw.world_bank_indicators").fetchall() == [(2024,)]


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("MOTHERDUCK_TOKEN"), reason="needs MOTHERDUCK_TOKEN")
def test_live_motherduck_load_is_idempotent() -> None:
    scratch = RawTable(
        source="frankfurter",
        name="_smoke_frankfurter_rates",
        columns=FRANKFURTER_RATES.columns,
        partition_column=FRANKFURTER_RATES.partition_column,
    )
    response = _response(_rate("2024-01-02", "USD", 0.0324))
    with connect("md:egp") as con:
        try:
            write_response(con, scratch, response)
            first = con.execute(
                f"SELECT * EXCLUDE (_ingested_at) FROM raw.{scratch.name}"
            ).fetchall()
            write_response(con, scratch, response)
            second = con.execute(
                f"SELECT * EXCLUDE (_ingested_at) FROM raw.{scratch.name}"
            ).fetchall()
        finally:
            con.execute(f"DROP TABLE IF EXISTS raw.{scratch.name}")

    assert len(first) == 1
    assert second == first
