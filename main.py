"""
Monthly KPI ETL — entry point

CLI commands (via typer):
    prepare    Parse KPI xlsx files → CSV intermediates
    transform  CSV intermediates → DuckDB tables + parquet
    load       DuckDB tables → Postgres
    etl        Run prepare → transform → load in sequence

Usage:
    python main.py prepare   --raw ./data/raw  --working ./data/working
    python main.py transform --working ./data/working --derived ./data/derived
    python main.py load      --derived ./data/derived
    python main.py etl       --raw ./data/raw --working ./data/working --derived ./data/derived

Directory arguments default to values in config.json.
Set POSTGRES_DSN in the environment (or a .env file) before running load/etl.
"""
import json
import os
import shutil
import zipfile
from pathlib import Path

import duckdb
import typer
from dotenv import load_dotenv
from tqdm import tqdm

from parsers.utils import parse_state_dept_supplier_sheet
import parsers.kpi_timeseries as p_timeseries
import parsers.kpi_by_store as p_by_store
import parsers.kpi_by_item as p_by_item
from transform.kpi import ALL_LOADERS
from load.postgres import load_all_tables

load_dotenv()

app = typer.Typer(pretty_exceptions_enable=False)

# ---------------------------------------------------------------------------
# Config helpers
# ---------------------------------------------------------------------------

_CONFIG_PATH = Path(__file__).parent / "config.json"


def _load_config() -> dict:
    if _CONFIG_PATH.exists():
        with open(_CONFIG_PATH) as f:
            return json.load(f)
    return {}


def _resolve(cli_value: Path | None, config_key: str, default: str) -> Path:
    if cli_value:
        return cli_value
    cfg = _load_config()
    return Path(cfg.get("data_directories", {}).get(config_key, default))


# ---------------------------------------------------------------------------
# Prepare helpers
# ---------------------------------------------------------------------------

def _unzip_raw_files(raw_dir: Path) -> None:
    """Unzip supplier zips, then unzip KPI.YYYYMM.zip files inside kpi_reports/."""
    # Step 1: unzip top-level supplier zips (e.g. ACOL_9377778115306.zip)
    top_zips = sorted(raw_dir.glob("*.zip"))
    if top_zips:
        print(f"Unzipping {len(top_zips)} supplier zip(s)...")
        for zip_path in top_zips:
            try:
                with zipfile.ZipFile(zip_path, "r") as zf:
                    zf.extractall(zip_path.parent)
                print(f"  Extracted: {zip_path.name}")
            except zipfile.BadZipFile:
                print(f"  [WARN] Skipping bad zip: {zip_path.name}")

    # Step 2: unzip KPI.YYYYMM.zip files inside kpi_reports/ subfolders
    kpi_zips = sorted(raw_dir.rglob("kpi_reports/*.KPI.*.zip"))
    if kpi_zips:
        print(f"Unzipping {len(kpi_zips)} KPI report zip(s)...")
        for zip_path in kpi_zips:
            try:
                with zipfile.ZipFile(zip_path, "r") as zf:
                    zf.extractall(zip_path.parent)
                print(f"  Extracted: {zip_path.name}")
            except zipfile.BadZipFile:
                print(f"  [WARN] Skipping bad zip: {zip_path.name}")


def _get_kpi_files(directory: Path) -> list[Path]:
    return sorted(directory.rglob("*.xlsx"))


def _convert_kpi_files_to_csv(working_dir: Path) -> None:
    """Parse each KPI xlsx → 6 CSV files (one per output table)."""
    kpi_files = _get_kpi_files(working_dir)
    if not kpi_files:
        print(f"[WARN] No KPI xlsx files found in {working_dir}")
        return

    for path in tqdm(kpi_files, desc="Parsing KPI xlsx"):
        stem = path.stem

        # Graphs sheet → kpi_timeseries
        p_timeseries.parse(path).write_csv(path.parent / f"{stem}.kpi_timeseries.csv")

        # By State / Dept / Supplier — parse once, write three CSVs
        sections = parse_state_dept_supplier_sheet(path)
        sections["state"].write_csv(path.parent / f"{stem}.kpi_by_state.csv")
        sections["dept"].write_csv(path.parent / f"{stem}.kpi_by_dept.csv")
        sections["supplier"].write_csv(path.parent / f"{stem}.kpi_by_supplier.csv")

        # By Store sheet → kpi_by_store
        p_by_store.parse(path).write_csv(path.parent / f"{stem}.kpi_by_store.csv")

        # By Item sheet → kpi_by_item
        p_by_item.parse(path).write_csv(path.parent / f"{stem}.kpi_by_item.csv")


# ---------------------------------------------------------------------------
# CLI commands
# ---------------------------------------------------------------------------

@app.command()
def prepare(
    raw: Path = typer.Option(None, help="Directory containing raw KPI xlsx files"),
    working: Path = typer.Option(None, help="Working directory for CSV intermediates"),
):
    """
    Parse KPI xlsx files into CSV intermediates.

    Copies xlsx files from --raw into --working, then parses each file's
    4 sheets into 6 CSV files (one per output table).
    """
    raw_dir = _resolve(raw, "raw", "./data/raw")
    working_dir = _resolve(working, "working", "./data/working")
    working_dir.mkdir(parents=True, exist_ok=True)

    _unzip_raw_files(raw_dir)

    xlsx_files = sorted(raw_dir.rglob("*.KPI.*.xlsx"))
    print(f"Copying {len(xlsx_files)} KPI xlsx file(s) to working directory...")
    for src in xlsx_files:
        dest = working_dir / src.name
        if not dest.exists():
            shutil.copy2(src, dest)

    print("Parsing KPI xlsx files → CSV...")
    _convert_kpi_files_to_csv(working_dir)
    print("Prepare complete.")


@app.command()
def transform(
    working: Path = typer.Option(None, help="Working directory containing CSV intermediates"),
    derived: Path = typer.Option(None, help="Output directory for DuckDB + parquet files"),
):
    """
    Load CSV intermediates into DuckDB and write parquet snapshots.

    Reads all *kpi_*.csv files from --working (searched recursively) and
    loads them into 6 DuckDB tables. Each table is also exported to parquet
    in --derived.
    """
    working_dir = _resolve(working, "working", "./data/working")
    derived_dir = _resolve(derived, "derived", "./data/derived")
    derived_dir.mkdir(parents=True, exist_ok=True)

    db_path = str(derived_dir / "kpi.duckdb")

    with duckdb.connect(db_path) as con:
        for loader in ALL_LOADERS:
            table = loader.__name__.replace("load_", "")
            print(f"Loading {table}...")
            loader(con, derived_dir, working_dir)

    print(f"Transform complete. DuckDB: {db_path}")


@app.command()
def load(
    derived: Path = typer.Option(None, help="Directory containing kpi.duckdb"),
):
    """
    Load DuckDB tables into Postgres.

    Reads POSTGRES_DSN from the environment. Creates tables in Postgres if
    they don't exist, then appends all rows from DuckDB.
    """
    derived_dir = _resolve(derived, "derived", "./data/derived")
    db_path = str(derived_dir / "kpi.duckdb")

    pg_dsn = os.getenv("POSTGRES_DSN")
    if not pg_dsn:
        typer.echo("Error: POSTGRES_DSN environment variable is not set.", err=True)
        raise typer.Exit(1)

    print("Loading KPI tables into Postgres...")
    with duckdb.connect(db_path) as con:
        load_all_tables(con, pg_dsn)

    print("Load complete.")


@app.command()
def etl(
    raw: Path = typer.Option(None, help="Directory containing raw KPI xlsx files"),
    working: Path = typer.Option(None, help="Working directory for CSV intermediates"),
    derived: Path = typer.Option(None, help="Output directory for DuckDB + parquet files"),
):
    """Run the full prepare → transform → load pipeline in sequence."""
    prepare(raw=raw, working=working)
    transform(working=working, derived=derived)
    load(derived=derived)


if __name__ == "__main__":
    app()
