"""
Transform: CSV → DuckDB

Each function reads CSV files from the working directory via DuckDB's
read_csv glob, applies type coercions, stores the result as a named table,
and writes a parquet snapshot to the derived directory.

All CSVs are produced by the prepare step (parsers → csv).
Filename conventions must match the glob patterns here:
    *kpi_timeseries*.csv
    *kpi_by_state*.csv
    *kpi_by_dept*.csv
    *kpi_by_supplier*.csv
    *kpi_by_store*.csv
    *kpi_by_item*.csv
"""
import sys
from pathlib import Path

import duckdb
from duckdb import DuckDBPyConnection, IOException


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _handle_no_csv(e: IOException, con: DuckDBPyConnection, table_name: str, schema: dict[str, str]):
    """Create an empty typed table when no CSV files match the glob."""
    schema_with_filename = {**schema, "filename": "VARCHAR"}
    cols = ", ".join(f"{col} {dtype}" for col, dtype in schema_with_filename.items())
    print(f"[WARN] No CSV files found for {table_name}: {e}", file=sys.stderr)
    print(f"[INFO] Creating empty table: {table_name}_raw")
    con.execute(f"CREATE TABLE {table_name}_raw ({cols})")


def _clean_column_names(con: DuckDBPyConnection, table_name: str):
    """Strip leading underscores from column names (e.g. _class → class)."""
    result = con.execute(f"SELECT * FROM {table_name} LIMIT 0")
    for col in [desc[0] for desc in result.description]:
        clean = col.lstrip("_")
        if clean != col:
            con.execute(f'ALTER TABLE {table_name} RENAME COLUMN "{col}" TO "{clean}"')


def _save_parquet(con: DuckDBPyConnection, table_name: str, output_dir: Path):
    parquet_path = str(output_dir / f"{table_name}.parquet")
    con.execute(f"COPY {table_name} TO '{parquet_path}'")


def _load(
    con: DuckDBPyConnection,
    output_dir: Path,
    working_dir: Path,
    table_name: str,
    file_pattern: str,
    raw_schema: dict[str, str],
    select_expr: str,
):
    """Core loader: CSV glob → raw table → typed table → parquet."""
    # Anchor the glob to working_dir so we never pick up CSVs from other
    # directories (e.g. mwe_old_codebase) that happen to live under the repo root.
    scoped_pattern = str(working_dir.resolve()) + "/" + file_pattern
    create_raw = f"""
    CREATE OR REPLACE TABLE {table_name}_raw AS
    SELECT * FROM read_csv(
        '{scoped_pattern}',
        union_by_name   = true,
        null_padding    = true,
        filename        = true,
        ignore_errors   = true,
        normalize_names = true,
        nullstr         = ['.UNK', '#N/A', ''],
        columns         = {raw_schema}
    )
    """
    try:
        con.execute(create_raw)
    except IOException as e:
        _handle_no_csv(e, con, table_name, raw_schema)

    _clean_column_names(con, f"{table_name}_raw")
    con.execute(
        f"CREATE OR REPLACE TABLE {table_name} AS SELECT {select_expr} FROM {table_name}_raw"
    )
    _save_parquet(con, table_name, output_dir)


# ---------------------------------------------------------------------------
# Public loaders — one per KPI output table
# ---------------------------------------------------------------------------

def load_kpi_timeseries(con: DuckDBPyConnection, output_dir: Path, working_dir: Path):
    """
    Load kpi_timeseries CSVs into DuckDB.

    | Column        | Type    |
    |---------------|---------|
    | supplier_name | VARCHAR |
    | report_date   | DATE    |
    | metric        | VARCHAR |
    | year          | INTEGER |
    | month         | VARCHAR |
    | value         | DOUBLE  |
    """
    _load(
        con, output_dir, working_dir,
        table_name="kpi_timeseries",
        file_pattern="**/*kpi_timeseries*.csv",
        raw_schema={
            "supplier_name": "VARCHAR",
            "report_date":   "VARCHAR",
            "metric":        "VARCHAR",
            "year":          "VARCHAR",
            "month":         "VARCHAR",
            "value":         "VARCHAR",
        },
        select_expr="""
            supplier_name,
            CAST(report_date AS DATE)      AS report_date,
            metric,
            TRY_CAST(year AS INTEGER)      AS year,
            month,
            TRY_CAST(value AS DOUBLE)      AS value
        """,
    )


def load_kpi_by_state(con: DuckDBPyConnection, output_dir: Path, working_dir: Path):
    """
    Load kpi_by_state CSVs into DuckDB.

    | Column        | Type    |
    |---------------|---------|
    | supplier_name | VARCHAR |
    | report_date   | DATE    |
    | period        | VARCHAR |
    | dimension     | VARCHAR |
    | kpi           | VARCHAR |
    | value         | DOUBLE  |
    """
    _load(
        con, output_dir, working_dir,
        table_name="kpi_by_state",
        file_pattern="**/*kpi_by_state*.csv",
        raw_schema={
            "supplier_name": "VARCHAR",
            "report_date":   "VARCHAR",
            "period":        "VARCHAR",
            "dimension":     "VARCHAR",
            "kpi":           "VARCHAR",
            "value":         "VARCHAR",
        },
        select_expr="""
            supplier_name,
            CAST(report_date AS DATE)  AS report_date,
            period,
            dimension,
            kpi,
            TRY_CAST(value AS DOUBLE)  AS value
        """,
    )


def load_kpi_by_dept(con: DuckDBPyConnection, output_dir: Path, working_dir: Path):
    """
    Load kpi_by_dept CSVs into DuckDB.

    Same schema as kpi_by_state; dimension holds the department name.
    """
    _load(
        con, output_dir, working_dir,
        table_name="kpi_by_dept",
        file_pattern="**/*kpi_by_dept*.csv",
        raw_schema={
            "supplier_name": "VARCHAR",
            "report_date":   "VARCHAR",
            "period":        "VARCHAR",
            "dimension":     "VARCHAR",
            "kpi":           "VARCHAR",
            "value":         "VARCHAR",
        },
        select_expr="""
            supplier_name,
            CAST(report_date AS DATE)  AS report_date,
            period,
            dimension,
            kpi,
            TRY_CAST(value AS DOUBLE)  AS value
        """,
    )


def load_kpi_by_supplier(con: DuckDBPyConnection, output_dir: Path, working_dir: Path):
    """
    Load kpi_by_supplier CSVs into DuckDB.

    Same schema as kpi_by_state; dimension holds the supplier code+name.
    """
    _load(
        con, output_dir, working_dir,
        table_name="kpi_by_supplier",
        file_pattern="**/*kpi_by_supplier*.csv",
        raw_schema={
            "supplier_name": "VARCHAR",
            "report_date":   "VARCHAR",
            "period":        "VARCHAR",
            "dimension":     "VARCHAR",
            "kpi":           "VARCHAR",
            "value":         "VARCHAR",
        },
        select_expr="""
            supplier_name,
            CAST(report_date AS DATE)  AS report_date,
            period,
            dimension,
            kpi,
            TRY_CAST(value AS DOUBLE)  AS value
        """,
    )


def load_kpi_by_store(con: DuckDBPyConnection, output_dir: Path, working_dir: Path):
    """
    Load kpi_by_store CSVs into DuckDB.

    | Column        | Type    |
    |---------------|---------|
    | supplier_name | VARCHAR |
    | report_date   | DATE    |
    | period        | VARCHAR |
    | state         | VARCHAR |
    | store_id      | INTEGER |
    | store_name    | VARCHAR |
    | kpi           | VARCHAR |
    | value         | DOUBLE  |
    """
    _load(
        con, output_dir, working_dir,
        table_name="kpi_by_store",
        file_pattern="**/*kpi_by_store*.csv",
        raw_schema={
            "supplier_name": "VARCHAR",
            "report_date":   "VARCHAR",
            "period":        "VARCHAR",
            "state":         "VARCHAR",
            "store_id":      "VARCHAR",
            "store_name":    "VARCHAR",
            "kpi":           "VARCHAR",
            "value":         "VARCHAR",
        },
        select_expr="""
            supplier_name,
            CAST(report_date AS DATE)      AS report_date,
            period,
            state,
            TRY_CAST(store_id AS INTEGER)  AS store_id,
            store_name,
            kpi,
            TRY_CAST(value AS DOUBLE)      AS value
        """,
    )


def load_kpi_by_item(con: DuckDBPyConnection, output_dir: Path, working_dir: Path):
    """
    Load kpi_by_item CSVs into DuckDB.

    | Column         | Type    |
    |----------------|---------|
    | supplier_name  | VARCHAR |
    | report_date    | DATE    |
    | department     | VARCHAR |
    | sub_department | VARCHAR |
    | class          | VARCHAR |
    | item_id        | VARCHAR |
    | item_name      | VARCHAR |
    | grade          | VARCHAR |
    | state          | VARCHAR |
    | status         | VARCHAR |
    """
    _load(
        con, output_dir, working_dir,
        table_name="kpi_by_item",
        file_pattern="**/*kpi_by_item*.csv",
        raw_schema={
            "supplier_name":  "VARCHAR",
            "report_date":    "VARCHAR",
            "department":     "VARCHAR",
            "sub_department": "VARCHAR",
            "class":          "VARCHAR",
            "item_id":        "VARCHAR",
            "item_name":      "VARCHAR",
            "grade":          "VARCHAR",
            "state":          "VARCHAR",
            "status":         "VARCHAR",
        },
        select_expr="""
            supplier_name,
            CAST(report_date AS DATE)  AS report_date,
            department,
            sub_department,
            class,
            item_id,
            item_name,
            grade,
            state,
            status
        """,
    )


# Convenience: run all 6 loaders in dependency order
ALL_LOADERS = [
    load_kpi_timeseries,
    load_kpi_by_state,
    load_kpi_by_dept,
    load_kpi_by_supplier,
    load_kpi_by_store,
    load_kpi_by_item,
]
