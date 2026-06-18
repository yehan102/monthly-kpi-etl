"""
Parser: kpi_by_item

Source sheet: 'By Item'
Output table: kpi_by_item

Schema:
    supplier_name   VARCHAR
    report_date     DATE
    department      VARCHAR
    sub_department  VARCHAR
    class           VARCHAR
    item_id         VARCHAR
    item_name       VARCHAR
    grade           VARCHAR
    state           VARCHAR
    status          VARCHAR

Sheet layout:
    - Header row identified by col A == 'Department'.
    - Cols: Department (A), Sub-Department (B), Class (C), Item ID (D),
            Item Name (E), Grade (F), then state columns (ACT, NQ, NSW, etc.).
    - Each data row is unpivoted once per state column.
    - Rows with col A == None, 'Total', or missing item_id (col D) are skipped.
"""
from pathlib import Path

import polars as pl

from parsers.utils import open_sheet, parse_filename

_SCHEMA = {
    "supplier_name": pl.Utf8,
    "report_date": pl.Date,
    "department": pl.Utf8,
    "sub_department": pl.Utf8,
    "class": pl.Utf8,
    "item_id": pl.Utf8,
    "item_name": pl.Utf8,
    "grade": pl.Utf8,
    "state": pl.Utf8,
    "status": pl.Utf8,
}

_STATE_COLS = {"ACT", "NQ", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA"}


def parse(path: Path) -> pl.DataFrame:
    """Parse the 'By Item' sheet into a long-format per-item-per-state DataFrame."""
    supplier_name, report_date = parse_filename(path)
    rows = open_sheet(path, "By Item")
    if not rows:
        return pl.DataFrame(schema=_SCHEMA)

    # Locate header row: col A == 'Department'
    header_idx: int | None = None
    for i, row in enumerate(rows):
        if row and isinstance(row[0], str) and row[0].strip() == "Department":
            header_idx = i
            break
    if header_idx is None:
        return pl.DataFrame(schema=_SCHEMA)

    header_row = rows[header_idx]

    # Build state column map: {col_index: state_name}
    state_col_map: dict[int, str] = {
        j: str(val).strip()
        for j, val in enumerate(header_row)
        if isinstance(val, str) and val.strip() in _STATE_COLS
    }

    records: list[dict] = []

    for data_row in rows[header_idx + 1 :]:
        if not data_row or all(v is None for v in data_row):
            continue
        col_a = data_row[0]
        if col_a is None or (isinstance(col_a, str) and col_a.strip() == "Total"):
            continue

        item_id_raw = data_row[3] if len(data_row) > 3 else None
        if item_id_raw is None:
            continue

        department = str(col_a).strip()
        sub_dept = str(data_row[1]).strip() if len(data_row) > 1 and data_row[1] is not None else None
        cls = str(data_row[2]).strip() if len(data_row) > 2 and data_row[2] is not None else None
        item_id = str(item_id_raw).strip()
        item_name = str(data_row[4]).strip() if len(data_row) > 4 and data_row[4] is not None else None
        grade = str(data_row[5]).strip() if len(data_row) > 5 and data_row[5] is not None else None

        for col_idx, state in state_col_map.items():
            status_raw = data_row[col_idx] if col_idx < len(data_row) else None
            records.append(
                {
                    "supplier_name": supplier_name,
                    "report_date": report_date,
                    "department": department,
                    "sub_department": sub_dept,
                    "class": cls,
                    "item_id": item_id,
                    "item_name": item_name,
                    "grade": grade,
                    "state": state,
                    "status": str(status_raw).strip() if status_raw is not None else None,
                }
            )

    return pl.DataFrame(records, schema=_SCHEMA) if records else pl.DataFrame(schema=_SCHEMA)
