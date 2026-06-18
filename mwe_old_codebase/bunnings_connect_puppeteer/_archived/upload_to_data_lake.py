#!/usr/bin/env -S uv run --script
# /// script
# dependencies = [
#   "duckdb",
#   "tqdm",
#   "pyarrow",
# ]
# ///

# * TODO Simplify this script
# ** TODO upload the duckdb
# ** TODO create parquets for each
# ** TODO name parquets with from and to
# ** TODO upload the csv files

import os
import duckdb
import json
import sys
import subprocess
from pathlib import Path
from datetime import datetime
from tqdm import tqdm
import time

from main import DERIVED
from upload_to_clickhouse import Table

"""
Upload the database to the s3 bucket.

This assumes:

    1. Minio-client is available as mcli in $PATH
    2. ~/.mcli/config.json contains an entry for the bucket configured as `bc`
"""

BUCKET_NAME = "bc"
MCCLI_BIN = "mcli"


def load_config():
    """
    Load MinIO configuration from ~/.mcli/config.json
    """
    config_path = os.path.expanduser("~/.mcli/config.json")
    try:
        with open(config_path, "r") as f:
            config = json.load(f)
            if "aliases" not in config or BUCKET_NAME not in config["aliases"]:
                raise ValueError(f"Missing {BUCKET_NAME} alias in MinIO config")
            return config["aliases"][BUCKET_NAME]
    except FileNotFoundError:
        print(f"Error: Config file not found at {config_path}")
        sys.exit(1)
    except json.JSONDecodeError:
        print(f"Error: Invalid JSON in config file {config_path}")
        sys.exit(1)
    except Exception as e:
        print(f"Error loading config: {e}")
        sys.exit(1)


def create_mc_config_cmd(config):
    """
    Generate command to configure MinIO client using credentials from config
    """
    return [
        MCCLI_BIN,
        "alias",
        "set",
        BUCKET_NAME,
        config["url"],
        config["accessKey"],
        config["secretKey"],
        # "--api",
        # config["api"],
    ]


def get_file_size(file_path):
    """Get file size in bytes"""
    return os.path.getsize(file_path)


def upload_file(source_path: str, bucket: str, target_path: str):
    """
    Upload file to S3-compatible storage using MinIO client with progress display

    Args:
        source_path: Local path to the file
        bucket: Name of the target bucket
        target_path: Target path in the bucket
    """
    file_size = get_file_size(source_path)
    print(
        f"Uploading {source_path} ({file_size / 1024 / 1024:.2f} MB) to {bucket}/{target_path}"
    )

    # Run the upload command with stdout/stderr forwarded to show progress bar
    cmd = [MCCLI_BIN, "cp", source_path, f"{BUCKET_NAME}/{bucket}/{target_path}"]

    # Show upload progress by redirecting subprocess output to terminal
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
        bufsize=1,
    )

    # Print output in real time
    if stdout := process.stdout:
        for line in stdout:
            print(line, end="")

    # Wait for process to complete and check return code
    return_code = process.wait()
    if return_code != 0:
        print(f"Error: Upload failed with return code {return_code}")
        sys.exit(1)

    print(f"Successfully uploaded {source_path} to {bucket}/{target_path}")


def get_date_range(db_path: Path) -> tuple[str, str]:
    # Extract date range from database
    with duckdb.connect(db_path) as con:
        try:
            oldest_date = con.execute("SELECT min(wk_start) from inventory").pl().item()
            newest_date = con.execute("SELECT max(wk_start) from inventory").pl().item()
            print(f"Database contains data from {oldest_date} to {newest_date}")
        except Exception as e:
            print(f"Warning: Could not extract date range from database: {e}")
            # Fallback to current date if database query fails
            oldest_date = "unknown"
            newest_date = datetime.now().strftime("%Y-%m-%d")

    return (str(oldest_date), str(newest_date))


def configure_minio_client():
    # Load MinIO configuration
    config = load_config()

    # Configure MinIO client
    print("Configuring MinIO client...")
    mc_config = create_mc_config_cmd(config)
    result = subprocess.run(mc_config, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Error configuring MinIO client: {result.stderr}")
        sys.exit(1)


def main():
    oldest_date, newest_date = get_date_range(DERIVED / "all.duckdb")

    # Create a filename based on date range
    bucket_name = "bunnings-connect-datalake"
    target_path = f"data/transformed/{oldest_date}_to_{newest_date}"
    print(f"{bucket_name}/{target_path}")

    configure_minio_client()
    duckdb_path = DERIVED / "all.duckdb"

    # Upload the file
    upload_file(str(duckdb_path), bucket_name, f"{target_path}/all.duckdb")

    for file in os.listdir(DERIVED):
        upload_file(str(DERIVED / file), bucket_name, f"{target_path}/{file}")


if __name__ == "__main__":
    main()
