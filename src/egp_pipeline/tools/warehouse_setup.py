"""Create the MotherDuck database and its layer schemas, then list them (phase 2 smoke check).

Run with ``just md-setup``. Safe to rerun: every statement is ``IF NOT EXISTS``.
DuckDB reads the token from the ``MOTHERDUCK_TOKEN`` env var.
"""

import os
import sys

import duckdb

DATABASE = "egp"
SCHEMAS = ("raw", "staging", "marts", "analytics")


def connect_motherduck() -> duckdb.DuckDBPyConnection:
    """Connect to MotherDuck and make sure the project database exists."""
    conn = duckdb.connect("md:")
    conn.execute(f"CREATE DATABASE IF NOT EXISTS {DATABASE}")
    return conn


def ensure_schemas(conn: duckdb.DuckDBPyConnection) -> list[str]:
    """Create the layer schemas in ``DATABASE`` and return every schema it has, sorted."""
    for schema in SCHEMAS:
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {DATABASE}.{schema}")
    rows = conn.execute(
        "SELECT schema_name FROM information_schema.schemata "
        "WHERE catalog_name = ? ORDER BY schema_name",
        [DATABASE],
    ).fetchall()
    return [row[0] for row in rows]


def main() -> int:
    """CLI entry point: set up the database and print its schemas."""
    if not os.environ.get("MOTHERDUCK_TOKEN"):
        print(
            "MOTHERDUCK_TOKEN is not set. Add it to .env (see docs/setup_motherduck.md).",
            file=sys.stderr,
        )
        return 1
    conn = connect_motherduck()
    try:
        schemas = ensure_schemas(conn)
    finally:
        conn.close()
    print(f"MotherDuck database '{DATABASE}' schemas: {', '.join(schemas)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
