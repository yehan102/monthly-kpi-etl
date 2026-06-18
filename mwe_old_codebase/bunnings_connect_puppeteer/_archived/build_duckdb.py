#!/usr/bin/env -S uv run --script
# /// script
# dependencies = [
#   "tqdm",
#   "duckdb",
#   "polars",
#   "xlsx2csv",
#   "pyarrow",
# ]
# ///


from enum import Enum
from pathlib import Path
from duckdb import DuckDBPyConnection
from tqdm import tqdm
from upload_to_clickhouse import Table
from xlsx2csv import Xlsx2csv
import duckdb
import os
import polars as pl
import shutil


class FileType(Enum):
    INV = "inventory"
    GAP = "gap"
    TSR = "tsr"


RAW = Path("./data/raw")
DERIVED = Path("./data/derived")
WORKING = Path("./data/working")


def main():
    # Setup the working directory and unzip the files
    setup_working_directory(RAW, WORKING)

    # Unzip the files
    unzip_files(WORKING)

    # Process Excel files: convert TSR and GAP data to CSV format with appropriate transformations
    convert_tsr_files_to_csv(WORKING)
    convert_gap_files_to_csv(WORKING)

    # Create a duckdb database
    DB_PATH = str(Path(DERIVED / "all.duckdb"))
    try:
        os.remove(DB_PATH)
    except FileNotFoundError:
        pass
    con = duckdb.connect(DB_PATH)

    # Import into duckdb with some cleaning
    gap_df = combine_all_csv_files__gap(con, file_type=FileType.GAP)
    tsr_df = combine_all_csv_files__tsr(con, file_type=FileType.TSR)
    inv_df = combine_all_csv_files__inv(con, file_type=FileType.INV)

    # Refactored into a separate function
    print(inv_df)


def combine_all_gaps(con: duckdb.DuckDBPyConnection):
    con.execute(
        "SELECT * FROM read_xlsx('**/*TSR*.xlsx', stop_at_empty = false, sheet=)"
    )


def save_parquet(con: DuckDBPyConnection, table_name):
    con.execute(f"COPY {table_name} TO '{parquet_path(table_name)}'")


def parquet_path(tbl: str) -> str:
    return str(DERIVED / f"{tbl}.parquet")


def read_csv_files_to_dataframes(
    files: list[str], file_type: str
) -> list[pl.DataFrame]:
    """
    Read CSV files into polars dataframes.

    Args:
        files (list[str]): List of CSV file paths to read.
        file_type (str): Type of files being read (for logging purposes).

    Returns:
        list[pl.DataFrame]: List of polars dataframes created from the CSV files.
    """
    dataframes = []

    for file in files:
        print(f"Reading {file}...")
        try:
            df = pl.read_csv(file)
            dataframes.append(df)
            print(f"Successfully read {file} into dataframe")
        except Exception as e:
            print(f"Error reading {file}: {e}")

    # Print the number of dataframes created
    print(f"Created {len(dataframes)} dataframes from {file_type} CSV files")

    return dataframes


def rebuild_directory_tree(files: list[Path]):
    """
    Rebuilds the directory structure based on a list of file paths.

    This function creates directories corresponding to the relative paths of the files
    in the DERIVED directory, maintaining the same structure as in the RAW directory.

    Args:
        files (list[Path]): A list of Path objects representing file paths to process.

    Returns:
        None
    """
    # Make the corresponding directories
    rel_paths = [os.path.relpath(os.path.abspath(f), start=RAW) for f in files]
    dirs = list(set([os.path.dirname(os.path.join(DERIVED, f)) for f in rel_paths]))
    print(dirs)
    [os.makedirs(f, exist_ok=True) for f in dirs]
    # print(files)


if __name__ == "__main__":
    main()
