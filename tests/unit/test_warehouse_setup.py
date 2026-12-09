"""Tests for the MotherDuck setup and smoke check, run against a local in-memory DuckDB."""

from collections.abc import Iterator

import duckdb
import pytest

from egp_pipeline.tools import warehouse_setup
from egp_pipeline.tools.warehouse_setup import DATABASE, SCHEMAS, ensure_schemas, main


@pytest.fixture
def conn() -> Iterator[duckdb.DuckDBPyConnection]:
    """A local connection with an attached database named like the MotherDuck one."""
    con = duckdb.connect()
    con.execute(f"ATTACH ':memory:' AS {DATABASE}")
    yield con
    con.close()


def test_ensure_schemas_creates_every_layer(conn: duckdb.DuckDBPyConnection) -> None:
    assert set(SCHEMAS) <= set(ensure_schemas(conn))


def test_ensure_schemas_is_idempotent(conn: duckdb.DuckDBPyConnection) -> None:
    first = ensure_schemas(conn)

    assert ensure_schemas(conn) == first


def test_main_fails_clearly_without_token(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("MOTHERDUCK_TOKEN", raising=False)

    assert main() == 1
    assert "MOTHERDUCK_TOKEN" in capsys.readouterr().err


def test_main_sets_up_schemas_and_lists_them(
    conn: duckdb.DuckDBPyConnection,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("MOTHERDUCK_TOKEN", "test-token")
    monkeypatch.setattr(warehouse_setup, "connect_motherduck", lambda: conn)

    assert main() == 0
    out = capsys.readouterr().out
    for schema in SCHEMAS:
        assert schema in out
