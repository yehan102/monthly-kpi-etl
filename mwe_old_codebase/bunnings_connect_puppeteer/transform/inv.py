from pathlib import Path
import duckdb
from duckdb import IOException

from transform.utils import (
    FileType,
    clean_duckdb_columns,
    handle_no_csv_files,
    save_parquet,
)


def combine_all_csv_files__inv(con: duckdb.DuckDBPyConnection, output_directory: Path):
    """
    Combines all CSV files of a specified type using DuckDB.

    Args:
        file_type (FileType): Enum value indicating which type of files to process
                             (INV, GAP, or TSR)

    Returns:
        pl.DataFrame: Combined Polars dataframe with all data from matching CSV files

    Clickhouse Schema:
        | Name                   | Type                   |
        |------------------------|------------------------|
        | `supplier_id`          | LowCardinality(String) |
        | `wk_start`             | Date                   |
        | `item_id`              | UInt32                 |
        | `store_id`             | UInt16                 |
        | `department`           | LowCardinality(String) |
        | `sub_department`       | LowCardinality(String) |
        | `class`                | LowCardinality(String) |
        | `sub_class`            | LowCardinality(String) |
        | `item_desc`            | String                 |
        | `status`               | LowCardinality(String) |
        | `state`                | LowCardinality(String) |
        | `store_name`           | LowCardinality(String) |
        | `units_sold`           | Int32                  |
        | `sales_value`          | Float32                |
        | `cost`                 | Float32                |
        | `gp_dollar`            | Float32                |
        | `soh`                  | Int32                  |
        | `soh_value`            | Float64                |
        | `ebs_grade`            | LowCardinality(String) |
        | `asr_planner_cd`       | LowCardinality(String) |
        | `inv_min`              | Int32                  |
        | `inv_max`              | Int32                  |
        | `ranged_day_count`     | String                 |
        | `instock_day_count`    | String                 |
        | `age_stock_band`       | LowCardinality(String) |
        | `age_stock`            | LowCardinality(String) |
        | `total_order_units`    | Int32                  |
        | `total_received_value` | Float64                |
        | `total_order_value`    | Float64                |
        | `sum_of_soh`           | Int32                  |
        | `total_received_units` | Int32                  |
    """
    file_type = FileType.INV
    table_name = file_type.value
    file_pattern = f"**/*{file_type.name}*.csv"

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
        nullstr=['.UNK', '#N/A', '']
    );
    """

    schema = {
        "fin_yr": "BIGINT",
        "month": "BIGINT",
        "wk_start": "BIGINT",
        "fy_wk": "BIGINT",
        "cal_wk": "BIGINT",
        "department": "VARCHAR",
        "sub_department": "VARCHAR",
        "class": "VARCHAR",
        "sub_class": "VARCHAR",
        "item": "VARCHAR",
        "description": "VARCHAR",
        "status": "VARCHAR",
        "supplier": "VARCHAR",
        "state": "VARCHAR",
        "store": "BIGINT",
        "store_name": "VARCHAR",
        "units_sold": "DOUBLE",
        "sales_value": "DOUBLE",
        "cost": "DOUBLE",
        "gp_dollar": "DOUBLE",
        "soh": "DOUBLE",
        "soh_value": "DOUBLE",
        "ebs_grade": "VARCHAR",
        "asr_planner_cd": "VARCHAR",
        "inv_min": "DOUBLE",
        "inv_max": "DOUBLE",
        "ranged_day_count": "VARCHAR",
        "instock_day_count": "VARCHAR",
        "age_stock_band": "VARCHAR",
        "age_stock": "VARCHAR",
        "total_received_units": "VARCHAR",
        "total_order_units": "VARCHAR",
        "total_received_value": "VARCHAR",
        "total_order_value": "VARCHAR",
    }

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

    # Adjust any columns
    clean_duckdb_columns(con, f"{table_name}_raw")

    # Now apply the schema transformations directly in DuckDB
    transform_query = f"""
    CREATE TABLE {table_name} AS
    SELECT
        supplier AS supplier_id,
        CAST(STRPTIME(CAST(wk_start AS VARCHAR), '%Y%m%d') AS DATE) AS wk_start,
        CAST(item AS UINTEGER) AS item_id,
        CAST(store AS USMALLINT) AS store_id,
        department,
        sub_department,
        class,
        sub_class,
        description AS item_desc,
        status,
        state,
        store_name,
        CAST(units_sold AS INTEGER) AS units_sold,
        CAST(sales_value AS REAL) AS sales_value,
        CAST(cost AS REAL) AS cost,
        CAST(gp_dollar AS REAL) AS gp_dollar,
        CAST(soh AS INTEGER) AS soh,
        CAST(soh_value AS DOUBLE) AS soh_value,
        ebs_grade,
        asr_planner_cd,
        CAST(inv_min AS INTEGER) AS inv_min,
        CAST(inv_max AS INTEGER) AS inv_max,
        ranged_day_count,
        instock_day_count,
        age_stock_band,
        age_stock,
        CAST(CAST(total_order_units AS DOUBLE) AS INTEGER) AS total_order_units,
        CAST(total_received_value AS DOUBLE) AS total_received_value,
        CAST(total_order_value AS DOUBLE) AS total_order_value,
        CAST(soh AS INTEGER) AS sum_of_soh,
        CAST(CAST(total_received_units AS DOUBLE) AS INTEGER) AS total_received_units,
        filename
    FROM {table_name}_raw;
    """

    con.execute(transform_query)

    save_parquet(con, table_name, output_directory)

    df = con.execute(f"SELECT * FROM {table_name}").pl()
    return df
