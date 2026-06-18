"""
Parser: kpi_timeseries

Source sheet: 'Graphs'
Output table: kpi_timeseries

Schema:
    supplier_name  VARCHAR
    report_date    DATE
    metric         VARCHAR
    year           INTEGER
    month          VARCHAR
    value          DOUBLE

Sheet layout:
    Metric blocks are stacked vertically. Each block has:
    - A label row (col B = display metric name)
    - A month-header row (col A = metric key, cols B+ = month abbreviations)
    - One or more year rows (col A = year integer, cols B+ = values)

    Blocks are detected by finding rows where col B == 'Jul' (first month
    of the Australian financial year). YTD and Total columns are skipped.
"""
from pathlib import Path

import polars as pl

from parsers.utils import col_period_map, open_sheet, parse_filename

_SCHEMA = {
    "supplier_name": pl.Utf8,
    "report_date": pl.Date,
    "metric": pl.Utf8,
    "year": pl.Int32,
    "month": pl.Utf8,
    "value": pl.Float64,
}


def parse(path: Path) -> pl.DataFrame:
    """Parse the 'Graphs' sheet into a long-format timeseries DataFrame."""
    supplier_name, report_date = parse_filename(path)
    rows = open_sheet(path, "Graphs")
    if not rows:
        return pl.DataFrame(schema=_SCHEMA)

    records: list[dict] = []

    for i, row in enumerate(rows):
        # Block header: col B (index 1) is the first financial-year month
        if not (len(row) > 1 and row[1] == "Jul"):
            continue

        # Month headers: skip YTD, Total, and None
        months: list[str] = []
        month_cols: list[int] = []
        for j in range(1, len(row)):
            val = row[j]
            if isinstance(val, str) and val not in ("YTD", "Total"):
                months.append(val)
                month_cols.append(j)

        # Metric display name: col B of the nearest preceding non-empty row
        metric: str | None = None
        for prev_i in range(i - 1, -1, -1):
            prev = rows[prev_i]
            if any(v is not None for v in prev):
                if len(prev) > 1 and prev[1] is not None:
                    metric = str(prev[1]).strip()
                break
        if not metric:
            continue

        # Collect year rows immediately following the header row
        j = i + 1
        while j < len(rows):
            data_row = rows[j]
            col_a = data_row[0] if data_row else None
            if not isinstance(col_a, (int, float)) or not (2000 <= int(col_a) <= 2100):
                break
            year = int(col_a)
            for k, col_idx in enumerate(month_cols):
                val = data_row[col_idx] if col_idx < len(data_row) else None
                records.append(
                    {
                        "supplier_name": supplier_name,
                        "report_date": report_date,
                        "metric": metric,
                        "year": year,
                        "month": months[k],
                        "value": float(val) if val is not None else None,
                    }
                )
            j += 1

    return pl.DataFrame(records, schema=_SCHEMA) if records else pl.DataFrame(schema=_SCHEMA)
