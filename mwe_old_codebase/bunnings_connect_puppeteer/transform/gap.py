from pathlib import Path
import sys
import polars as pl
import duckdb
from duckdb import IOException

from transform.utils import (
    FileType,
    clean_duckdb_columns,
    handle_no_csv_files,
    save_parquet,
)


def combine_all_csv_files__gap(con: duckdb.DuckDBPyConnection, output_directory: Path):
    """
    Reads all the csv files into duckdb and then uses a duckdb command to
    transform the table into the following format for clickhouse:

    | Name                     | Type                   |
    |--------------------------|------------------------|
    | Date                     | Date                   |
    | `supplier_id`            | LowCardinality(String) |
    | `supplier_name`          | LowCardinality(String) |
    | `store_id`               | UInt16                 |
    | `store_name`             | LowCardinality(String) |
    | `outstanding_po_details` | String                 |
    | `operations_region`      | LowCardinality(String) |
    | `location_type`          | LowCardinality(String) |
    | `department`             | LowCardinality(String) |
    | `sub_department`         | LowCardinality(String) |
    | `class`                  | LowCardinality(String) |
    | `min_stock_level_qty`    | UInt16                 |
    | `max_stock_level_qty`    | UInt16                 |
    | `item_id`                | UInt32                 |
    | `item_desc`              | String                 |
    | `item_grade`             | LowCardinality(String) |
    | `item_status`            | LowCardinality(String) |
    | `gap_check_reason`       | LowCardinality(String) |
    | `total_soh_qty`          | UInt16                 |
    | `top_stock_soh_qty`      | UInt16                 |
    | `sales_qty_last_30_days` | Int16                  |
    | `cos_soh_qty`            | Int16                  |

    """
    file_type = FileType.GAP
    table_name = file_type.value
    file_pattern = f"**/*{file_type.name}*.csv"

    schema = {
        "supplier": "VARCHAR",
        "location": "VARCHAR",
        "outstanding_po_details": "VARCHAR",
        "operations_region": "VARCHAR",
        "location_type": "VARCHAR",
        "department": "VARCHAR",
        "sub_department": "VARCHAR",
        "class": "VARCHAR",
        "min_stock_level_qty": "VARCHAR",
        "max_stock_level_qty": "VARCHAR",
        "item": "VARCHAR",
        "item_grade": "VARCHAR",
        "item_status": "VARCHAR",
        "gap_check_reason": "VARCHAR",
        "total_soh_qty": "VARCHAR",
        "top_stock_soh_qty": "VARCHAR",
        "cos_soh_qty": "VARCHAR",
        "sales_qty_last_30_days": "VARCHAR",
    }

    # First create the initial table from CSV files
    create_query_auto = f"""
    CREATE TABLE {table_name}_raw AS
    SELECT * FROM read_csv_auto(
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

    create_query = f"""
    CREATE TABLE {table_name}_raw AS
    SELECT * FROM read_csv_auto(
        '{file_pattern}',
        union_by_name=true,
        null_padding=true,
        filename=true,
        ignore_errors=true,
        normalize_names=true,
        nullstr=['.UNK', '#N/A', '']
    );
    """

    try:
        con.execute(create_query)
    except IOException as e:
        handle_no_csv_files(e, con, table_name, schema)

    # Adjust any columns
    clean_duckdb_columns(con, f"{table_name}_raw")

    # Now transform the schema to match ClickHouse requirements
    # NOTE it seems total_soh_qty can have negatives! don't use unsigned integers
    transform_query = f"""
    CREATE TABLE {table_name} AS
    SELECT
        CAST(STRPTIME(str_split(str_split(filename, '/')[-1], '.')[-2], '%Y%m%d') AS DATE) AS date,
        SPLIT_PART(supplier, ' - ', 1) AS supplier_id,
        SPLIT_PART(supplier, ' - ', 2) AS supplier_name,
        CAST(SPLIT_PART(location, ' - ', 1) AS USMALLINT) AS store_id,
        SPLIT_PART(location, ' - ', 2) AS store_name,
        outstanding_po_details,
        operations_region,
        location_type,
        department,
        sub_department,
        class,
        CAST(min_stock_level_qty AS USMALLINT) AS min_stock_level_qty,
        CAST(max_stock_level_qty AS USMALLINT) AS max_stock_level_qty,
        CAST(SPLIT_PART(item, ' - ', 1) AS UINTEGER) AS item_id,
        SPLIT_PART(item, ' - ', 2) AS item_desc,
        item_grade,
        item_status,
        gap_check_reason,
        CAST(total_soh_qty AS SMALLINT) AS total_soh_qty,
        CAST(top_stock_soh_qty AS SMALLINT) AS top_stock_soh_qty,
        CAST(sales_qty_last_30_days AS SMALLINT) AS sales_qty_last_30_days,
        CAST(cos_soh_qty AS SMALLINT) AS cos_soh_qty,
        filename
    FROM {table_name}_raw;
    """

    con.execute(transform_query)

    save_parquet(con, table_name, output_directory)

    return con.execute(f"SELECT * FROM {table_name}").pl()
