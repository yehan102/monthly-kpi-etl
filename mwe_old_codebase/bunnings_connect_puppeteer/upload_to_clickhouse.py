#!/usr/bin/env -S uv run --script
# /// script
# dependencies = [
#   "polars",
#   "tqdm",
#   "clickhouse_connect",
#   "duckdb",
#   "pyarrow",
#   "python-dotenv",
# ]
# ///

from enum import Enum
import os
from clickhouse_connect.driver.client import Client
import duckdb
import clickhouse_connect
import polars as pl
from tqdm.auto import tqdm
import math
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


def connect_to_clickhouse(
    host: str = "arhisj0zwt.ap-southeast-2.aws.clickhouse.cloud",
    user: str = "default",
    password: str | None = None,
):
    """
    Connect to ClickHouse database and return client.

    Args:
        host (str): ClickHouse host
        user (str): ClickHouse user
        password (str, optional): Password for authentication. If None, read from environment variable.

    Returns:
        Client: ClickHouse client connection

    Raises:
        ValueError: If password is not provided and not in environment
        ConnectionError: If connection to ClickHouse fails

    Note:
        Consider adjusting the send_receive_timeout (https://clickhouse.com/docs/integrations/python)
    """
    # Get password from environment if not provided
    if password is None:
        password = os.getenv("CLICKHOUSE_PASSWORD")
        if not password:
            raise ValueError(
                "$CLICKHOUSE_PASSWORD environment variable is required but unset"
            )

    try:
        client = clickhouse_connect.get_client(
            host=host,
            user=user,
            password=password,
            secure=True,
            connect_timeout=60 * 10,
            send_receive_timeout=60 * 10,
        )
        # Test connection with a simple query
        client.query("SELECT 1")
        return client
    except Exception as e:
        raise ConnectionError(f"Failed to connect to ClickHouse: {str(e)}") from e


################################################################################
## Upload Logic ################################################################
################################################################################


class Table(Enum):
    TSR = "tsr"
    GAP = "gap"
    INV = "inventory"


def get_pk_fields(table: Table) -> list[str]:
    """
    The PK should correspond to the ORDER BY field, hence order matters (so not a set)
    """
    pk_inv = ["supplier_id", "wk_start", "item_id", "store_id"]
    pk_gap = ["date", "supplier_id", "store_id", "item_id"]
    pk_tsr = ["date", "supplier_id", "store_id", "item_id"]

    match table:
        case Table.INV:
            return pk_inv
        case Table.GAP:
            return pk_gap
        case Table.TSR:
            return pk_tsr


def get_date_field(table: Table) -> str:
    """
    The PK should correspond to the ORDER BY field, hence order matters (so not a set)
    """
    match table:
        case Table.INV:
            return "wk_start"
        case Table.GAP:
            return "date"
        case Table.TSR:
            return "date"


def get_unique_data(
    client: Client,
    duckdb_con: duckdb.DuckDBPyConnection,
    table: Table,
    ) -> pl.DataFrame:
    """
    Retrieve unique data for a specified table by comparing local DuckDB data with ClickHouse data.

    The function identifies unique rows in the DuckDB table that do not exist in the ClickHouse table within the same date range.
    For 'inventory', it uses 'wk_start' as the date field, while 'gap' and 'tsr' use 'date'.

    Users may want to avoid using this and offload the deduplication to clickhouse (although this will incur compute cost on the Clickhouse side)

    Args:
        client (Client): Connected ClickHouse client.
        duckdb_con (duckdb.DuckDBPyConnection): DuckDB connection object.
        table (Table): Enum value representing the target table ('INV', 'GAP', or 'TSR').

    Returns:
        pl.DataFrame: Polars DataFrame containing unique rows from the DuckDB table not present in ClickHouse.
    """

    pk_fields = get_pk_fields(table)
    date_field = get_date_field(table)
    df = duckdb_con.execute(f"SELECT DISTINCT * FROM {table.value}").pl()
    if len(df) < 1:
        return df
    oldest_date = str(df.select(date_field).min().item())
    newest_date = str(df.select(date_field).max().item())
    n = len(df) + 1

    # Get Data from DB in the Same Time Window (Don't bother for TSR and Gap)
    query_atleast_as_new = f"""
    SELECT {", ".join(pk_fields)}
    FROM {table.value}
    WHERE
      CAST('{oldest_date}' AS DATE) <= {date_field} AND
      {date_field} <= CAST('{newest_date}' AS DATE) LIMIT {n}""".replace("\n", " ")

    print("Retrieving ClickHouse Data Within Time Span...", end="")

    # NOTE query_arrow gives date as U16, but query_df gives date as `datetime`, I'l just cast to stay in Arrow though.
    # clickhouse stores dates as U16, so we should favour explicit cast over invisible casting.
    # OTOH, the invisible casting is managed in a standardised way :shrug:
    recent_data = pl.DataFrame(client.query_arrow(query_atleast_as_new)).with_columns(
        pl.col(date_field).cast(pl.Date)
    )
    print("[DONE]")

    print("Identifying Unique Rows", end="")
    # Now keep only unique rows
    unique_data = df.join(other=recent_data, how="anti", on=pk_fields).drop("filename")
    print("[DONE]")

    return unique_data


def upload_to_clickhouse(
    df: pl.DataFrame, client: Client, table: Table, batch_size: int = 10_000
):
    """
    Upload a Polars DataFrame to ClickHouse in batches.

    Args:
        df (pl.DataFrame): Polars DataFrame to upload
        client (Client): Connected ClickHouse client
        batch_size (int, optional): Number of rows per batch. Defaults to 10,000.

    The function breaks the data into batches and uploads them sequentially to
    the 'inventory' / tsr / gap (see Table enum) table in ClickHouse using Arrow format, with a progress bar
    showing upload status.
    """
    if len(df) < 1:
        return None
    batch_size = 10_000
    num_batches = math.ceil(len(df) / batch_size)

    # Use tqdm to create a progress bar
    for i in tqdm(range(num_batches), desc="Uploading to ClickHouse"):
        # Get the batch
        start_idx = i * batch_size
        end_idx = min((i + 1) * batch_size, len(df))
        batch = df.slice(start_idx, end_idx - start_idx)

        # Upload the batch
        client.insert_arrow(table=table.value, arrow_table=batch.to_arrow())
        # client.insert_df(table=table.value, df=batch)

    client.command(f"OPTIMIZE TABLE {table.value} final")


# # # Get the new data
# con = duckdb.connect("./data/derived/all.duckdb")
#
# ################################################################################
# ## Inventory ###################################################################
# ################################################################################
#
# unique_data = get_unique_data(client, con, Table.INV)
# upload_to_clickhouse(unique_data, client, Table.INV)
#
#
# ################################################################################
# ## GAP #########################################################################
# ################################################################################
#
# unique_data = get_unique_data(client, con, Table.GAP)
# upload_to_clickhouse(unique_data, client, Table.GAP)
#
#
# ################################################################################
# ## TSR #########################################################################
# ################################################################################
#
# unique_data = get_unique_data(client, con, Table.TSR)
# upload_to_clickhouse(unique_data, client, Table.TSR)
