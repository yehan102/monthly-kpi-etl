from pathlib import Path
import duckdb

from transform.utils import (
    FileType,
    clean_duckdb_columns,
    handle_no_csv_files,
    save_parquet,
)


def combine_all_csv_files__tsr(con: duckdb.DuckDBPyConnection, output_directory: Path):
    """
    Combine all TSR CSV files into a single Parquet file with schema matching ClickHouse requirements.

    Args:
        csv_files (list[str]): List of TSR CSV file paths
        output_file (str): Path to save the combined Parquet file

        | Date                      | Date                   |
        |---------------------------|------------------------|
        | `supplier_id`             | LowCardinality(String) |
        | `supplier_name`           | LowCardinality(String) |
        | `model_warehouse_state`   | LowCardinality(String) |
        | `store_id`                | UInt16                 |
        | `store_name`              | LowCardinality(String) |
        | `department`              | LowCardinality(String) |
        | `sub_department`          | LowCardinality(String) |
        | `class`                   | LowCardinality(String) |
        | `item_id`                 | UInt32                 |
        | `item_desc`               | String                 |
        | `item_retail_grade`       | LowCardinality(String) |
        | `item_status`             | LowCardinality(String) |
        | `inventory_locator`       | String                 |
        | `soh_qty_top_stock`       | UInt16                 |
        | `soh_unit_cost_top_stock` | Float32                |
        | `soh_top_stock`           | Float64                |
        | `department_group`        | LowCardinality(String) |
        | `sub_department_group`    | LowCardinality(String) |
        | `class_group`             | LowCardinality(String) |
        | `item_group_number`       | String                 |
        | `item_group_desc`         | String                 |
    """
    file_type = FileType.TSR
    table_name = file_type.value
    file_pattern = f"**/*{file_type.name}*.csv"

    schema = {
        "supplier_code": "VARCHAR",
        "supplier_desc": "VARCHAR",
        "model_warehouse_state": "VARCHAR",
        "location_number": "BIGINT",
        "location_desc": "VARCHAR",
        "department": "VARCHAR",
        "sub_department": "VARCHAR",
        "class": "VARCHAR",
        "item_number": "VARCHAR",
        "item_desc": "VARCHAR",
        "item_retail_grade": "VARCHAR",
        "item_status": "VARCHAR",
        "inventory_locator": "VARCHAR",
        "soh_qty_top_stock": "BIGINT",
        "soh_unit_cost_top_stock": "DOUBLE",
        "soh_top_stock": "DOUBLE",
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
        nullstr=['.UNK', '#N/A', '']
    );
    """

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
    except duckdb.IOException as e:
        handle_no_csv_files(e, con, table_name, schema)

    # Adjust any columns
    clean_duckdb_columns(con, f"{table_name}_raw")

    # Now transform the schema to match ClickHouse requirements
    # NOTE the field soh_qty_top_stock can have negatives
    transform_query = f"""
    CREATE TABLE {table_name} AS
    SELECT
        -- Filename is `path/to/file/9377778115306.ACOL SKYLIGHTS & ROOF WINDOWS.TSR.20250331.…`
        CAST(filename
            -- Pull out Filename
            .str_split('/')[-1]
            -- Pull out the date component just before extension
            .str_split('.')[-2]
            -- Infer as Time
            .STRPTIME('%Y%m%d')
            -- cast as date not datetime
            AS DATE)
            -- Alias
            AS date,
        supplier_code AS supplier_id,
        supplier_desc AS supplier_name,
        model_warehouse_state,
        CAST(location_number AS USMALLINT) AS store_id,
        location_desc AS store_name,
        department,
        sub_department,
        class,
        CAST(item_number AS UINTEGER) AS item_id,
        item_desc,
        item_retail_grade,
        item_status,
        inventory_locator,
        CAST(soh_qty_top_stock AS SMALLINT) AS soh_qty_top_stock,
        CAST(soh_unit_cost_top_stock AS REAL) AS soh_unit_cost_top_stock,
        CAST(soh_top_stock AS DOUBLE) AS soh_top_stock,
        -- Derived fields
        SUBSTRING(department, 1, 3) AS department_group,
        SUBSTRING(sub_department, 1, 3) AS sub_department_group,
        SUBSTRING(class, 1, 3) AS class_group,
        CAST(item_number AS VARCHAR) AS item_group_number,
        item_desc AS item_group_desc,
        filename
    FROM {table_name}_raw;
    """

    con.execute(transform_query)
    save_parquet(con, table_name, output_directory)

    return con.execute(f"SELECT * FROM {table_name}").pl()
