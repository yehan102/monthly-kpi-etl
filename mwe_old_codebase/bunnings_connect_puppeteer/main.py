import json
import os
from pathlib import Path
import shutil
import duckdb
import typer
import subprocess as sp

from archive.upload_to_s3 import upload_directory_contents
from prepare.excel_to_csv import convert_gap_files_to_csv, convert_tsr_files_to_csv, convert_kpi_files_to_csv
from prepare.setup_working_directory import setup_working_directory
from prepare.unzip_files import compress_directory, unzip_files
from transform.gap import combine_all_csv_files__gap
from transform.inv import combine_all_csv_files__inv
from transform.tsr import combine_all_csv_files__tsr
from transform.kpi import (
    load_kpi_timeseries,
    load_kpi_by_state,
    load_kpi_by_dept,
    load_kpi_by_supplier,
    load_kpi_by_store,
    load_kpi_by_item,
)
from upload_to_clickhouse import (
    Table,
    connect_to_clickhouse,
    get_unique_data,
    upload_to_clickhouse,
)

app = typer.Typer(pretty_exceptions_enable=False)

with open("./config.json") as fp:
    d: dict[str, dict[str, str]] = json.load(fp)
    dd: dict[str, str] = d["data_directories"]
    RAW = Path(dd["raw"])
    DERIVED = Path(dd["derived"])
    WORKING = Path(dd["working"])
DB_PATH = str(Path(DERIVED / "all.duckdb"))
UPLOAD_DIR = DERIVED.parent / "archive"


@app.command()
def extract(ignore_kpi: bool = False):
    """
    Extract data by running a Deno script.

    The deno script will populate a directory './data/'

    Args:
        NOTE: This arg is not currently implemented
        ignore_kpi (bool, optional): Flag to ignore KPI processing.
            When set to True, passes '--ignore-kpi' to the Deno script.
            Defaults to False.
    """
    cmd = [
        "deno",
        "run",
        "--allow-sys",
        "--allow-env",
        "--allow-read",
        "--allow-write",
        "--allow-run",
        "--allow-net",
        "file.ts",
    ]
    if ignore_kpi:
        cmd.append("--ignore-kpi")
    out = sp.run(cmd)
    _ = out


@app.command()
def prepare():
    """
    Prepare data files for processing.

    This command:

        1. Sets up a clean working directory

        2. Extracts all ZIP archives in the working directory

        3. Converts TSR Excel files to CSV format with proper formatting

        4. Converts GAP Excel files to CSV format with proper formatting


    The prepared CSV files will be ready for the subsequent transform step.
    """
    setup_working_directory(RAW, WORKING)
    unzip_files(WORKING)
    convert_tsr_files_to_csv(WORKING)
    convert_gap_files_to_csv(WORKING)
    convert_kpi_files_to_csv(WORKING)


@app.command()
def transform():
    """
    Transform prepared CSV files into a consolidated DuckDB database.

    This command:

    1. Reads all GAP CSV files from the working directory and loads them into the database

    2. Reads all Inventory CSV files from the working directory and loads them into the database

    3. Reads all TSR CSV files from the working directory and loads them into the database

    The data is consolidated into a single DuckDB file for subsequent analysis or loading
    into other systems. All CSV files are recursively discovered in the working directory
    using the default duckdb globbing which walks the directories (`**/*.csv`).
    """
    with duckdb.connect(DB_PATH) as con:
        print("Loading Gap Files into Duckdb")
        gaps_df = combine_all_csv_files__gap(con, DERIVED)
        print("Loading Inventory Files into Duckdb")
        inv_df = combine_all_csv_files__inv(con, DERIVED)
        print("Loading TSR Files into Duckdb")
        tsr_df = combine_all_csv_files__tsr(con, DERIVED)
        print("Loading KPI Files into Duckdb")
        load_kpi_timeseries(con, DERIVED)
        load_kpi_by_state(con, DERIVED)
        load_kpi_by_dept(con, DERIVED)
        load_kpi_by_supplier(con, DERIVED)
        load_kpi_by_store(con, DERIVED)
        load_kpi_by_item(con, DERIVED)

        # Don't need the output, just the table in the db
        _ = gaps_df
        _ = inv_df
        _ = tsr_df


@app.command()
def load():
    """
    Load transformed data from DuckDB into ClickHouse for production use.

    This command:

    1. Establishes a connection to the ClickHouse database

    2. Reads data from the local DuckDB database

    3. For each table type, extracts only new/unique records not already in ClickHouse

    4. Uploads the unique records to the corresponding ClickHouse tables

    The load process implements idempotency to prevent duplicate records and
    efficiently handles large datasets by working with unique data only.
    """
    client = connect_to_clickhouse()
    with duckdb.connect(DB_PATH) as con:
        for table in Table:
            # NOTE comment this out on low memory machines.
            unique_data = get_unique_data(client, con, table)
            upload_to_clickhouse(unique_data, client, table)

def snapshot():
    # Get the current all.duckdb
    # Append one table from the new DB
    # Dump back to parquet
    # Upload to s3 bucket
    pass


@app.command()
def archive():
    """
    Archive processed data and raw files to an S3 bucket.

    This command:

    1. Creates a copy of all processed files in a dedicated upload directory

    2. Compresses the raw data directory into a zip archive

    3. Uploads the combined contents to an S3 bucket for long-term storage

    The files are copied before uploading to ensure data integrity and
    facilitate testing without modifying the original files.
    """
    # Create a Directory to upload
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    # Copy the files into the upload directory
    for file in os.listdir(DERIVED):
        shutil.copy(DERIVED / file, UPLOAD_DIR)

    # Zip up the Raw Data
    raw_zip_path = compress_directory(str(RAW))
    shutil.copy(raw_zip_path, UPLOAD_DIR)

    # Upload the contents
    upload_directory_contents(UPLOAD_DIR, DERIVED / "all.duckdb")




@app.command()
def cleanup():
    """
    Remove all temporary and generated directories.

    This command:

    1. Removes the upload directory containing archived data

    2. Removes the derived data directory with processed files

    3. Removes the raw data directory containing input files

    4. Removes the working directory used for file processing

    This cleanup ensures no residual files remain and prepares the system
    for a fresh ETL cycle. Use with caution as all data will be permanently deleted.
    """
    shutil.rmtree(str(UPLOAD_DIR))
    shutil.rmtree(str(DERIVED))
    shutil.rmtree(str(RAW))
    shutil.rmtree(str(WORKING))


@app.command()
def etl():
    """
    Execute the complete Extract, Transform, Load pipeline in sequence.

    This command runs the full data processing workflow:

    1. Extract - Retrieves data from source systems

    2. Prepare - Unzips files and converts to CSV format

    3. Transform - Consolidates data into a DuckDB database

    4. Load - Uploads unique records to ClickHouse

    5. Archive - Stores processed data in S3 for backup

    6. Cleanup - Removes temporary files and directories

    Use this command for one-time execution of the complete pipeline.
    For continuous operation, use the 'watch' command instead.
    """
    extract()
    prepare()
    transform()
    load()
    archive()
    cleanup()


@app.command()
def watch():
    """
    Run the ETL process every 24 hours, catching any errors except KeyboardInterrupt
    """
    import time

    try:
        while True:
            try:
                etl()
                print(
                    "ETL process completed successfully. Waiting 24 hours before next run..."
                )
            except KeyboardInterrupt:
                raise
            except Exception as e:
                print(f"Error during ETL process: {e}")
                print("Will retry in 24 hours...")

            # Wait for 24 hours (in seconds) (less runtime)
            time.sleep(23 * 60 * 60)
    except KeyboardInterrupt:
        print("Watch mode terminated by user.")


if __name__ == "__main__":
    app()
