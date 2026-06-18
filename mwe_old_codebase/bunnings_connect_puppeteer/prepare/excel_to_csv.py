from pathlib import Path
from tqdm import tqdm
import polars as pl
from xlsx2csv import Xlsx2csv
from prepare.utils import get_csv_name, get_files
from prepare.kpi_parsers import (
    parse_graphs,
    parse_by_state_dept_supplier,
    parse_by_store,
    parse_by_item,
)


def convert_gap_files_to_csv(working_directory: Path):
    """
    Convert GAP Excel files to CSV format and remove the last row.

    This function processes all Excel files with 'GAP' in their filename within the
    specified directory. It converts each file to CSV using polars, then removes the
    last row which contains summary/total information that should not be included
    in the dataset.

    Args:
        working_directory (Path): Directory path containing the GAP Excel files to process

    Returns:
        None: The function writes CSV files to disk but doesn't return any values
    """
    gap_files = get_files(working_directory, pattern="GAP", ext="xlsx")
    for file in tqdm(gap_files):
        # Convert the excel sheet to a csv
        csv_name = get_csv_name(file)
        # This is not extracting the correct field, use polars instead with the extension
        # Xlsx2csv(file, outputencoding="utf-8", sheet_id=0).convert(csv_name)
        pl.read_excel(
            file,
            engine="xlsx2csv",
            sheet_name="Gaps by Store",
            infer_schema_length=None,
        ).write_csv(csv_name)

        # Drop the last row (total)
        with open(csv_name, "r") as file:
            lines = file.readlines()

        # Remove the last row
        with open(csv_name, "w") as file:
            # NOTE -2 is correct here, it doesn't drop any data
            # Without it the additional info is errouneously included
            file.writelines(lines[:-2])
        # pl.read_csv(csv_name)


def convert_tsr_files_to_csv(working_dir: Path):
    """
    Convert TSR Excel files to CSV format and remove header and summary rows.

    This function processes all Excel files with 'TSR' in their filename within the
    specified directory. It converts each file to CSV using xlsx2csv, then removes
    the first two rows (which contain header information) and the last row (which
    contains summary/total information) that should not be included in the dataset.

    Args:
        working_dir (Path): Directory path containing the TSR Excel files to process

    Returns:
        None: The function writes CSV files to disk but doesn't return any values
    """
    tsr_files = get_files(working_dir, pattern="TSR", ext="xlsx")
    for tsr_file in tqdm(tsr_files):
        # Convert the excel sheet to a csv
        csv_name = get_csv_name(tsr_file)
        Xlsx2csv(tsr_file, outputencoding="utf-8", sheet_id=1).convert(csv_name)

        # Drop the first two rows (header)
        # Drop the last row (total)
        with open(csv_name, "r") as file:
            lines = file.readlines()

        # Remove the first two lines and the last line
        with open(csv_name, "w") as file:
            file.writelines(lines[2:-1])
        pl.read_csv(csv_name)


def convert_kpi_files_to_csv(working_directory: Path):
    kpi_files = get_files(working_directory, pattern="KPI", ext="xlsx")
    for file in tqdm(kpi_files):
        stem = file.stem  # e.g. "9377778051703.JAMES HARDIE AUSTRALIA P.L.KPI.202605"

        parse_graphs(file).write_csv(file.parent / f"{stem}.kpi_timeseries.csv")

        sections = parse_by_state_dept_supplier(file)
        sections["state"].write_csv(file.parent / f"{stem}.kpi_by_state.csv")
        sections["dept"].write_csv(file.parent / f"{stem}.kpi_by_dept.csv")
        sections["supplier"].write_csv(file.parent / f"{stem}.kpi_by_supplier.csv")

        parse_by_store(file).write_csv(file.parent / f"{stem}.kpi_by_store.csv")
        parse_by_item(file).write_csv(file.parent / f"{stem}.kpi_by_item.csv")
