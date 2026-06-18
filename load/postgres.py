"""
Load: DuckDB → Postgres

Uses DuckDB's built-in postgres_scanner extension to ATTACH a Postgres
database and INSERT directly from in-memory DuckDB tables.

Connection string is read from the POSTGRES_DSN environment variable or
can be passed explicitly. Format:
    host=<host> port=<port> dbname=<db> user=<user> password=<pw>

Tables are created in Postgres if they don't already exist (CREATE TABLE
IF NOT EXISTS), then new rows are appended. This is intentionally additive:
re-running the load for the same report_date is safe because callers can
use the dedup helper to filter before calling load().

Typical usage from main.py:
    with duckdb.connect(DB_PATH) as con:
        pg = connect_postgres()
        for table in KPI_TABLES:
            upsert_table(con, pg_dsn, table)
"""
import os

import duckdb
from duckdb import DuckDBPyConnection


# ---------------------------------------------------------------------------
# Table definitions (DuckDB type → Postgres DDL)
# ---------------------------------------------------------------------------

_TABLE_DDL: dict[str, str] = {
    "kpi_timeseries": """
        CREATE TABLE IF NOT EXISTS kpi_timeseries (
            supplier_name TEXT,
            report_date   DATE,
            metric        TEXT,
            year          INTEGER,
            month         TEXT,
            value         DOUBLE PRECISION
        )
    """,
    "kpi_by_state": """
        CREATE TABLE IF NOT EXISTS kpi_by_state (
            supplier_name TEXT,
            report_date   DATE,
            period        TEXT,
            dimension     TEXT,
            kpi           TEXT,
            value         DOUBLE PRECISION
        )
    """,
    "kpi_by_dept": """
        CREATE TABLE IF NOT EXISTS kpi_by_dept (
            supplier_name TEXT,
            report_date   DATE,
            period        TEXT,
            dimension     TEXT,
            kpi           TEXT,
            value         DOUBLE PRECISION
        )
    """,
    "kpi_by_supplier": """
        CREATE TABLE IF NOT EXISTS kpi_by_supplier (
            supplier_name TEXT,
            report_date   DATE,
            period        TEXT,
            dimension     TEXT,
            kpi           TEXT,
            value         DOUBLE PRECISION
        )
    """,
    "kpi_by_store": """
        CREATE TABLE IF NOT EXISTS kpi_by_store (
            supplier_name TEXT,
            report_date   DATE,
            period        TEXT,
            state         TEXT,
            store_id      INTEGER,
            store_name    TEXT,
            kpi           TEXT,
            value         DOUBLE PRECISION
        )
    """,
    "kpi_by_item": """
        CREATE TABLE IF NOT EXISTS kpi_by_item (
            supplier_name   TEXT,
            report_date     DATE,
            department      TEXT,
            sub_department  TEXT,
            class           TEXT,
            item_id         TEXT,
            item_name       TEXT,
            grade           TEXT,
            state           TEXT,
            status          TEXT
        )
    """,
}

KPI_TABLES = list(_TABLE_DDL.keys())


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def get_dsn() -> str:
    """Read the Postgres DSN from the environment.

    Expected env var: POSTGRES_DSN
    Format: 'host=localhost port=5432 dbname=mydb user=me password=secret'
    """
    dsn = os.getenv("POSTGRES_DSN")
    if not dsn:
        raise ValueError("POSTGRES_DSN environment variable is not set")
    return dsn


def load_all_tables(con: DuckDBPyConnection, pg_dsn: str | None = None) -> None:
    """Load all 6 KPI tables from DuckDB into Postgres.

    Installs + loads the postgres_scanner extension, attaches Postgres as
    a DuckDB schema alias 'pg', creates each table if missing, then
    appends all rows from the local DuckDB table.

    Args:
        con:    Open DuckDB connection containing the 6 KPI tables.
        pg_dsn: Postgres DSN string. If None, read from POSTGRES_DSN env var.
    """
    if pg_dsn is None:
        pg_dsn = get_dsn()

    con.execute("INSTALL postgres; LOAD postgres;")
    con.execute(f"ATTACH '{pg_dsn}' AS pg (TYPE POSTGRES)")

    for table_name, ddl in _TABLE_DDL.items():
        print(f"  → {table_name}", end=" ... ", flush=True)

        # Create table in Postgres if it doesn't exist
        # DuckDB forwards DDL through the attached postgres schema
        con.execute(f"CREATE TABLE IF NOT EXISTS pg.{table_name} AS SELECT * FROM {table_name} WHERE false")

        # Append rows
        con.execute(f"INSERT INTO pg.{table_name} SELECT * FROM {table_name}")
        row_count = con.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
        print(f"{row_count:,} rows inserted")

    con.execute("DETACH pg")


def delete_report_date(con: DuckDBPyConnection, report_date: str, pg_dsn: str | None = None) -> None:
    """Delete all rows for a given report_date from every KPI table in Postgres.

    Useful for idempotent re-loads: call this before load_all_tables() when
    re-processing a month that was already loaded.

    Args:
        con:         Open DuckDB connection (used to reach the Postgres attachment).
        report_date: ISO date string, e.g. '2026-05-01'.
        pg_dsn:      Postgres DSN. If None, read from POSTGRES_DSN env var.
    """
    if pg_dsn is None:
        pg_dsn = get_dsn()

    con.execute("INSTALL postgres; LOAD postgres;")
    con.execute(f"ATTACH '{pg_dsn}' AS pg (TYPE POSTGRES)")

    for table_name in KPI_TABLES:
        con.execute(
            f"DELETE FROM pg.{table_name} WHERE report_date = CAST('{report_date}' AS DATE)"
        )
        print(f"  → deleted {report_date} from {table_name}")

    con.execute("DETACH pg")
