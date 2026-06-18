from enum import Enum
import sys
import polars as pl
from pathlib import Path
import duckdb

from duckdb import DuckDBPyConnection, IOException

# import polars as pl


# TODO There's another one of these floating around, reconsider structure
class FileType(Enum):
    INV = "inventory"
    GAP = "gap"
    TSR = "tsr"


def save_parquet(
    con: duckdb.DuckDBPyConnection, table_name: str, output_directory: Path
):
    parquet_path = str(output_directory / f"{table_name}.parquet")
    con.execute(f"COPY {table_name} TO '{parquet_path}'")


def clean_duckdb_columns(con: duckdb.DuckDBPyConnection, table_name: str):
    """
    Apply the clean_colnames function over a duckdb table
    """
    df = con.query(f"SELECT * FROM {table_name} LIMIT 1").pl()
    colnames = df.columns
    fixed_columns = clean_colnames(df.columns)
    for bad, good in zip(colnames, fixed_columns):
        if bad != good:
            con.execute(f"ALTER TABLE {table_name} RENAME COLUMN {bad} TO {good}")


def clean_colnames(colnames):
    """
    Adjust any column names.

    - Remove leading _
        - Ocassionally `class` is read in as `_class` (same for `location` as `_location`)
    """
    return [colname.lstrip("_") for colname in colnames]


def create_empty_table_from_schema(
    con: DuckDBPyConnection, table_name: str, schema: dict[str, str]
) -> pl.DataFrame:
    columns = ", ".join(
        f"{column_name} {data_type}" for column_name, data_type in schema.items()
    )
    create_table_query = f"CREATE TABLE {table_name} ({columns});"
    con.execute(create_table_query)
    return con.execute(f"select * from {table_name}").pl()


def handle_no_csv_files(
    e: IOException, con: DuckDBPyConnection, table_name: str, schema: dict[str, str]
):
    """
    Handles missing csv files

    adds the filename col to the schema
    appends raw to the created column
    """
    schema["filename"] = "VARCHAR"
    # Catch OSError which includes IOError in Python 3
    print(f"Unable to create table from CSV Files: {e}", file=sys.stderr)
    print("Creating Empty Table from Schema")
    _ = create_empty_table_from_schema(con, f"{table_name}_raw", schema)
