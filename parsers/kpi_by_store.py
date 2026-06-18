"""
Parser: kpi_by_store

Source sheet: 'By Store'
Output table: kpi_by_store

Schema:
    supplier_name  VARCHAR
    report_date    DATE
    period         VARCHAR   (e.g. 'CURRENT FYTD', 'LAST MONTH TY', 'GROWTH')
    state          VARCHAR
    store_id       INTEGER
    store_name     VARCHAR
    kpi            VARCHAR
    value          DOUBLE

Sheet layout:
    - Period header row: col A = None, cols B+ = period labels (merged cells).
    - Column header row: col A = 'State', col B = 'Location', cols C+ = KPI names.
    - Data rows follow. Location format: '8092 - Store Name'.
    - Rows with col A == None or 'Total' are skipped.
"""
from pathlib import Path

import polars as pl

from parsers.utils import col_period_map, open_sheet, parse_filename

_SCHEMA = {
    "supplier_name": pl.Utf8,
    "report_date": pl.Date,
    "period": pl.Utf8,
    "state": pl.Utf8,
    "store_id": pl.Int32,
    "store_name": pl.Utf8,
    "kpi": pl.Utf8,
    "value": pl.Float64,
}


def parse(path: Path) -> pl.DataFrame:
    """Parse the 'By Store' sheet into a long-format DataFrame."""
    supplier_name, report_date = parse_filename(path)
    rows = open_sheet(path, "By Store")
    if not rows:
        return pl.DataFrame(schema=_SCHEMA)

    # Find column header row: col A == 'State', col B == 'Location'
    header_idx = next(
        (
            i for i, row in enumerate(rows)
            if row
            and str(row[0] or "").strip() == "State"
            and len(row) > 1
            and str(row[1] or "").strip() == "Location"
        ),
        None,
    )
    if header_idx is None or header_idx == 0:
        return pl.DataFrame(schema=_SCHEMA)

    header_row = rows[header_idx]
    period_map = col_period_map(rows[header_idx - 1])  # period row sits above

    col_to_kpi: dict[int, str] = {}
    for j in range(2, len(header_row)):  # skip State (0) and Location (1)
        if header_row[j] is not None:
            col_to_kpi[j] = str(header_row[j]).strip()

    records: list[dict] = []

    for data_row in rows[header_idx + 1 :]:
        if not data_row or all(v is None for v in data_row):
            continue
        col_a = data_row[0]
        if col_a is None or (isinstance(col_a, str) and col_a.strip() == "Total"):
            continue

        state = str(col_a).strip()
        location = data_row[1] if len(data_row) > 1 else None
        if location is None:
            continue

        location_str = str(location).strip()
        parts = location_str.split(" - ", 1)
        try:
            store_id: int | None = int(parts[0])
            store_name = parts[1] if len(parts) > 1 else location_str
        except ValueError:
            store_id = None
            store_name = location_str

        for j in range(2, len(data_row)):
            period = period_map.get(j)
            kpi = col_to_kpi.get(j)
            if period and kpi:
                val = data_row[j]
                records.append(
                    {
                        "supplier_name": supplier_name,
                        "report_date": report_date,
                        "period": period,
                        "state": state,
                        "store_id": store_id,
                        "store_name": store_name,
                        "kpi": kpi,
                        "value": float(val) if val is not None else None,
                    }
                )

    return pl.DataFrame(records, schema=_SCHEMA) if records else pl.DataFrame(schema=_SCHEMA)
