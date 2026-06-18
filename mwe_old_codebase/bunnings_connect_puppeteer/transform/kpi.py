from pathlib import Path
import duckdb
from duckdb import IOException

from transform.utils import (
    clean_duckdb_columns,
    handle_no_csv_files,
    save_parquet,
)


def _load(
    con: duckdb.DuckDBPyConnection,
    output_dir: Path,
    table_name: str,
    file_pattern: str,
    schema: dict[str, str],
    select: str,
):
    """Read CSVs → raw table → typed transform → parquet."""
    create_query = f"""
    CREATE TABLE {table_name}_raw AS
    SELECT * FROM read_csv(
        '{file_pattern}',
        union_by_name=true,
        null_padding=true,
        filename=true,
        ignore_errors=true,
        normalize_names=true,
        nullstr=['.UNK', '#N/A', ''],
        columns = {schema}
    );
    """
    try:
        con.execute(create_query)
    except IOException as e:
        handle_no_csv_files(e, con, table_name, schema)

    clean_duckdb_columns(con, f"{table_name}_raw")
    con.execute(f"CREATE TABLE {table_name} AS SELECT {select} FROM {table_name}_raw")
    save_parquet(con, table_name, output_dir)
    return con.execute(f"SELECT * FROM {table_name}").pl()


def load_kpi_timeseries(con: duckdb.DuckDBPyConnection, output_dir: Path):
    """
    Load KPI timeseries CSVs into DuckDB.

    | Name          | Type    |
    |---------------|---------|
    | supplier_name | VARCHAR |
    | report_date   | DATE    |
    | metric        | VARCHAR |
    | year          | INTEGER |
    | month         | VARCHAR |
    | value         | DOUBLE  |
    """
    return _load(
        con,
        output_dir,
        table_name="kpi_timeseries",
        file_pattern="**/*kpi_timeseries*.csv",
        schema={
            "supplier_name": "VARCHAR",
            "report_date": "VARCHAR",
            "metric": "VARCHAR",
            "year": "VARCHAR",
            "month": "VARCHAR",
            "value": "VARCHAR",
        },
        select="""
            supplier_name,
            CAST(report_date AS DATE) AS report_date,
            metric,
            CAST(year AS INTEGER) AS year,
            month,
            TRY_CAST(value AS DOUBLE) AS value
        """,
    )


def load_kpi_by_state(con: duckdb.DuckDBPyConnection, output_dir: Path):
    """
    Load KPI-by-state CSVs into DuckDB.

    | Name          | Type    |
    |---------------|---------|
    | supplier_name | VARCHAR |
    | report_date   | DATE    |
    | period        | VARCHAR |
    | dimension     | VARCHAR |
    | kpi           | VARCHAR |
    | value         | DOUBLE  |
    """
    return _load(
        con,
        output_dir,
        table_name="kpi_by_state",
        file_pattern="**/*kpi_by_state*.csv",
        schema={
            "supplier_name": "VARCHAR",
            "report_date": "VARCHAR",
            "period": "VARCHAR",
            "dimension": "VARCHAR",
            "kpi": "VARCHAR",
            "value": "VARCHAR",
        },
        select="""
            supplier_name,
            CAST(report_date AS DATE) AS report_date,
            period,
            dimension,
            kpi,
            TRY_CAST(value AS DOUBLE) AS value
        """,
    )


def load_kpi_by_dept(con: duckdb.DuckDBPyConnection, output_dir: Path):
    """
    Load KPI-by-department CSVs into DuckDB.

    Same shape as kpi_by_state; dimension holds the department name.
    """
    return _load(
        con,
        output_dir,
        table_name="kpi_by_dept",
        file_pattern="**/*kpi_by_dept*.csv",
        schema={
            "supplier_name": "VARCHAR",
            "report_date": "VARCHAR",
            "period": "VARCHAR",
            "dimension": "VARCHAR",
            "kpi": "VARCHAR",
            "value": "VARCHAR",
        },
        select="""
            supplier_name,
            CAST(report_date AS DATE) AS report_date,
            period,
            dimension,
            kpi,
            TRY_CAST(value AS DOUBLE) AS value
        """,
    )


def load_kpi_by_supplier(con: duckdb.DuckDBPyConnection, output_dir: Path):
    """
    Load KPI-by-supplier CSVs into DuckDB.

    Same shape as kpi_by_state; dimension holds the supplier code+name
    (e.g. 'HAR005 - JAMES HARDIE AUSTRALIA P/L').
    """
    return _load(
        con,
        output_dir,
        table_name="kpi_by_supplier",
        file_pattern="**/*kpi_by_supplier*.csv",
        schema={
            "supplier_name": "VARCHAR",
            "report_date": "VARCHAR",
            "period": "VARCHAR",
            "dimension": "VARCHAR",
            "kpi": "VARCHAR",
            "value": "VARCHAR",
        },
        select="""
            supplier_name,
            CAST(report_date AS DATE) AS report_date,
            period,
            dimension,
            kpi,
            TRY_CAST(value AS DOUBLE) AS value
        """,
    )


def load_kpi_by_store(con: duckdb.DuckDBPyConnection, output_dir: Path):
    """
    Load KPI-by-store CSVs into DuckDB.

    | Name          | Type    |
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
    return _load(
        con,
        output_dir,
        table_name="kpi_by_store",
        file_pattern="**/*kpi_by_store*.csv",
        schema={
            "supplier_name": "VARCHAR",
            "report_date": "VARCHAR",
            "period": "VARCHAR",
            "state": "VARCHAR",
            "store_id": "VARCHAR",
            "store_name": "VARCHAR",
            "kpi": "VARCHAR",
            "value": "VARCHAR",
        },
        select="""
            supplier_name,
            CAST(report_date AS DATE) AS report_date,
            period,
            state,
            TRY_CAST(store_id AS INTEGER) AS store_id,
            store_name,
            kpi,
            TRY_CAST(value AS DOUBLE) AS value
        """,
    )


def load_kpi_by_item(con: duckdb.DuckDBPyConnection, output_dir: Path):
    """
    Load KPI-by-item CSVs into DuckDB.

    | Name           | Type    |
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
    return _load(
        con,
        output_dir,
        table_name="kpi_by_item",
        file_pattern="**/*kpi_by_item*.csv",
        schema={
            "supplier_name": "VARCHAR",
            "report_date": "VARCHAR",
            "department": "VARCHAR",
            "sub_department": "VARCHAR",
            "class": "VARCHAR",
            "item_id": "VARCHAR",
            "item_name": "VARCHAR",
            "grade": "VARCHAR",
            "state": "VARCHAR",
            "status": "VARCHAR",
        },
        select="""
            supplier_name,
            CAST(report_date AS DATE) AS report_date,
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
