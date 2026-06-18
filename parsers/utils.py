"""
Shared utilities for KPI xlsx parsing.

All individual parser modules import from here to avoid duplicating filename
parsing, merged-cell handling, and the shared 'By State By Dept By Supplier'
sheet parser.
"""
import datetime
import warnings
from pathlib import Path

import openpyxl
import polars as pl


# ---------------------------------------------------------------------------
# Filename helpers
# ---------------------------------------------------------------------------

def parse_filename(path: Path) -> tuple[str, datetime.date]:
    """Extract (supplier_name, report_date) from a KPI xlsx filename.

    Expected format: {org_id}.{SUPPLIER NAME}.KPI.{YYYYMM}.xlsx
    Splits on '.KPI.' so supplier names containing periods are preserved.
    """
    stem = path.stem
    before_kpi, yyyymm = stem.split(".KPI.")
    supplier_name = before_kpi.split(".", 1)[1]
    return supplier_name, datetime.date(int(yyyymm[:4]), int(yyyymm[4:6]), 1)


# ---------------------------------------------------------------------------
# Sheet helpers
# ---------------------------------------------------------------------------

def col_period_map(period_row: list) -> dict[int, str]:
    """Build col-index → period-name from a merged-cell period header row.

    openpyxl returns None for every cell in a merged range except the
    top-left cell. We propagate the last-seen non-None value forward so
    every data column gets the correct period label.
    """
    result: dict[int, str] = {}
    current: str | None = None
    for i, val in enumerate(period_row):
        if val is not None and i > 0:
            current = str(val).strip()
        if current is not None and i > 0:
            result[i] = current
    return result


def open_sheet(path: Path, sheet_name: str) -> list[list]:
    """Open an xlsx sheet and return all rows as lists of raw cell values.

    Uses data_only=True so formula cells return their cached value.
    Suppresses openpyxl warnings about unsupported extensions.
    Returns [] if the sheet does not exist in the workbook.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = openpyxl.load_workbook(path, data_only=True)
    if sheet_name not in wb.sheetnames:
        return []
    return [[cell.value for cell in row] for row in wb[sheet_name].iter_rows()]


# ---------------------------------------------------------------------------
# Shared parser: "By State By Dept By Supplier" sheet
# ---------------------------------------------------------------------------

_SECTION_SCHEMA: dict[str, type] = {
    "supplier_name": pl.Utf8,
    "report_date": pl.Date,
    "period": pl.Utf8,
    "dimension": pl.Utf8,
    "kpi": pl.Utf8,
    "value": pl.Float64,
}

_SECTIONS = {"State": "state", "Department": "dept", "Supplier": "supplier"}


def parse_state_dept_supplier_sheet(path: Path) -> dict[str, pl.DataFrame]:
    """Parse all three pivot tables from 'By State By Dept By Supplier'.

    Opens the sheet once and returns {"state": df, "dept": df, "supplier": df}.
    Each individual kpi_by_state / kpi_by_dept / kpi_by_supplier module
    delegates here and extracts the relevant key.

    Sheet layout:
    - A single period header row sits immediately above the first section.
    - Three sections stacked vertically, each starting with a header row
      whose col A value is 'State', 'Department', or 'Supplier'.
    - KPI column names come from cols B+ of the section header row.
    - Data rows follow until the next section header (or end of sheet).
    - Rows with col A == None or 'Total' are skipped.
    """
    empty = {k: pl.DataFrame(schema=_SECTION_SCHEMA) for k in ("state", "dept", "supplier")}

    supplier_name, report_date = parse_filename(path)
    rows = open_sheet(path, "By State By Dept By Supplier")
    if not rows:
        return empty

    # Locate section header rows by col A value
    section_header_rows: list[tuple[int, str, list]] = [
        (i, _SECTIONS[row[0].strip()], row)
        for i, row in enumerate(rows)
        if row and isinstance(row[0], str) and row[0].strip() in _SECTIONS
    ]
    if not section_header_rows or section_header_rows[0][0] == 0:
        return empty

    # Period header is the row immediately above the first section header
    period_map = col_period_map(rows[section_header_rows[0][0] - 1])

    buckets: dict[str, list[dict]] = {"state": [], "dept": [], "supplier": []}

    for idx, (header_idx, section_key, header_row) in enumerate(section_header_rows):
        col_to_kpi = {
            j: str(header_row[j]).strip()
            for j in range(1, len(header_row))
            if header_row[j] is not None
        }
        end_idx = (
            section_header_rows[idx + 1][0]
            if idx + 1 < len(section_header_rows)
            else len(rows)
        )
        for data_row in rows[header_idx + 1 : end_idx]:
            if not data_row or all(v is None for v in data_row):
                continue
            col_a = data_row[0]
            if col_a is None or (isinstance(col_a, str) and col_a.strip() == "Total"):
                continue
            dimension = str(col_a).strip()
            for j in range(1, len(data_row)):
                period = period_map.get(j)
                kpi = col_to_kpi.get(j)
                if period and kpi:
                    val = data_row[j]
                    buckets[section_key].append(
                        {
                            "supplier_name": supplier_name,
                            "report_date": report_date,
                            "period": period,
                            "dimension": dimension,
                            "kpi": kpi,
                            "value": float(val) if val is not None else None,
                        }
                    )

    return {
        k: (
            pl.DataFrame(records, schema=_SECTION_SCHEMA)
            if records
            else pl.DataFrame(schema=_SECTION_SCHEMA)
        )
        for k, records in buckets.items()
    }
