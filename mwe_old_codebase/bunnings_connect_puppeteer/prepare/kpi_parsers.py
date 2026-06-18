import datetime
from pathlib import Path

import openpyxl
import polars as pl


def _parse_filename(path: Path) -> tuple[str, datetime.date]:
    # e.g. '9377778051703.JAMES HARDIE AUSTRALIA P.L.KPI.202605.xlsx'
    stem = path.stem  # strip .xlsx
    before_kpi, yyyymm = stem.split(".KPI.")
    supplier_name = before_kpi.split(".", 1)[1]
    report_date = datetime.date(int(yyyymm[:4]), int(yyyymm[4:6]), 1)
    return supplier_name, report_date


def _col_period_map(period_row: list) -> dict[int, str]:
    """
    Build col-index → period-name from a period header row.

    openpyxl returns None for every cell inside a merged range except the
    top-left cell. Propagating the last-seen non-None value forward gives
    us the correct period for every column.
    """
    result: dict[int, str] = {}
    current: str | None = None
    for i, val in enumerate(period_row):
        if val is not None and i > 0:
            current = str(val).strip()
        if current is not None and i > 0:
            result[i] = current
    return result


# ---------------------------------------------------------------------------
# 1a — Graphs sheet → kpi_timeseries
# ---------------------------------------------------------------------------

def parse_graphs(path: Path) -> pl.DataFrame:
    """
    Parse the 'Graphs' sheet into a long-format timeseries DataFrame.

    The sheet contains metric blocks stacked vertically.  Each block has a
    label row (col B = display metric name), a month-header row (col A =
    metric key, cols B+ = month abbreviations), and year rows (col A = year
    integer, cols B+ = values).  We detect blocks by finding rows where
    col B == 'Jul' (first month of the financial year).
    """
    supplier_name, report_date = _parse_filename(path)

    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Graphs"]
    rows = [[cell.value for cell in row] for row in ws.iter_rows()]

    schema = {
        "supplier_name": pl.Utf8,
        "report_date": pl.Date,
        "metric": pl.Utf8,
        "year": pl.Int32,
        "month": pl.Utf8,
        "value": pl.Float64,
    }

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
            # Year row: col A is a number in plausible year range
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

    return pl.DataFrame(records, schema=schema) if records else pl.DataFrame(schema=schema)


# ---------------------------------------------------------------------------
# 1b — By State By Dept By Supplier sheet → kpi_by_state / dept / supplier
# ---------------------------------------------------------------------------

def parse_by_state_dept_supplier(path: Path) -> dict[str, pl.DataFrame]:
    """
    Parse the 'By State By Dept By Supplier' sheet.

    Returns {"state": df, "dept": df, "supplier": df}.

    The sheet has three pivot tables stacked vertically. Each table's col A
    header ('State', 'Department', 'Supplier') acts as the section marker.
    A single period header row above the first section applies to all three.
    """
    supplier_name, report_date = _parse_filename(path)

    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["By State By Dept By Supplier"]
    rows = [[cell.value for cell in row] for row in ws.iter_rows()]

    schema = {
        "supplier_name": pl.Utf8,
        "report_date": pl.Date,
        "period": pl.Utf8,
        "dimension": pl.Utf8,
        "kpi": pl.Utf8,
        "value": pl.Float64,
    }

    _SECTIONS = {"State": "state", "Department": "dept", "Supplier": "supplier"}
    sections: dict[str, list[dict]] = {"state": [], "dept": [], "supplier": []}

    # Locate section header rows (col A in 'State'/'Department'/'Supplier')
    section_header_rows: list[tuple[int, str, list]] = []
    for i, row in enumerate(rows):
        if row and isinstance(row[0], str) and row[0].strip() in _SECTIONS:
            section_header_rows.append((i, _SECTIONS[row[0].strip()], row))

    # Period header row sits immediately above the first section header
    if not section_header_rows or section_header_rows[0][0] == 0:
        return {key: pl.DataFrame(schema=schema) for key in sections}
    col_to_period = _col_period_map(rows[section_header_rows[0][0] - 1])

    for idx, (header_idx, section_key, header_row) in enumerate(section_header_rows):
        # KPI name per column from the section header row itself
        col_to_kpi: dict[int, str] = {}
        for j in range(1, len(header_row)):
            if header_row[j] is not None:
                col_to_kpi[j] = str(header_row[j]).strip()

        # Data runs until the next section header (or end of sheet)
        next_idx = (
            section_header_rows[idx + 1][0]
            if idx + 1 < len(section_header_rows)
            else len(rows)
        )

        for data_row in rows[header_idx + 1 : next_idx]:
            if not data_row or all(v is None for v in data_row):
                continue
            col_a = data_row[0]
            if col_a is None or (isinstance(col_a, str) and col_a.strip() == "Total"):
                continue

            dimension = str(col_a).strip()
            for j in range(1, len(data_row)):
                period = col_to_period.get(j)
                kpi = col_to_kpi.get(j)
                if period and kpi:
                    val = data_row[j]
                    sections[section_key].append(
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
        key: (
            pl.DataFrame(records, schema=schema)
            if records
            else pl.DataFrame(schema=schema)
        )
        for key, records in sections.items()
    }


# ---------------------------------------------------------------------------
# 1c — By Store sheet → kpi_by_store
# ---------------------------------------------------------------------------

def parse_by_store(path: Path) -> pl.DataFrame:
    """
    Parse the 'By Store' sheet into a long-format DataFrame.

    Row 5 holds period labels (CURRENT FYTD / LAST MONTH TY / GROWTH).
    Row 6 holds column headers (State, Location, KPIs…).
    Data starts at row 7.
    The Location column has the format "8092 - Store Name".
    """
    supplier_name, report_date = _parse_filename(path)

    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["By Store"]
    rows = [[cell.value for cell in row] for row in ws.iter_rows()]

    # Find column header row: col A='State', col B='Location'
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

    schema = {
        "supplier_name": pl.Utf8,
        "report_date": pl.Date,
        "period": pl.Utf8,
        "state": pl.Utf8,
        "store_id": pl.Int32,
        "store_name": pl.Utf8,
        "kpi": pl.Utf8,
        "value": pl.Float64,
    }

    if header_idx is None or header_idx == 0:
        return pl.DataFrame(schema=schema)

    header_row = rows[header_idx]
    col_to_period = _col_period_map(rows[header_idx - 1])  # period row sits above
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
        location = data_row[1]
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
            period = col_to_period.get(j)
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

    return pl.DataFrame(records, schema=schema) if records else pl.DataFrame(schema=schema)


# ---------------------------------------------------------------------------
# 1d — By Item sheet → kpi_by_item
# ---------------------------------------------------------------------------

_STATE_COLS = {"ACT", "NQ", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA"}


def parse_by_item(path: Path) -> pl.DataFrame:
    """
    Parse the 'By Item' sheet into a long-format per-item-per-state DataFrame.

    The header row is identified by col A == 'Department'. State columns
    (ACT, NQ, NSW, NT, QLD, SA, TAS, VIC, WA) are identified by name in
    the header row. Each data row is unpivoted once per state.
    """
    supplier_name, report_date = _parse_filename(path)

    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["By Item"]
    rows = [[cell.value for cell in row] for row in ws.iter_rows()]

    schema = {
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

    # Locate header row: col A == 'Department'
    header_idx: int | None = None
    for i, row in enumerate(rows):
        if row and isinstance(row[0], str) and row[0].strip() == "Department":
            header_idx = i
            break
    if header_idx is None:
        return pl.DataFrame(schema=schema)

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

        item_id_raw = data_row[3] if len(data_row) > 3 else None  # col D
        if item_id_raw is None:
            continue

        department = str(col_a).strip()
        sub_department = str(data_row[1]).strip() if len(data_row) > 1 and data_row[1] is not None else None
        cls = str(data_row[2]).strip() if len(data_row) > 2 and data_row[2] is not None else None
        item_id = str(item_id_raw).strip()
        # col E (index 4) contains the item description (D:E are merged in header)
        item_name = str(data_row[4]).strip() if len(data_row) > 4 and data_row[4] is not None else None
        grade = str(data_row[5]).strip() if len(data_row) > 5 and data_row[5] is not None else None

        for col_idx, state in state_col_map.items():
            status_raw = data_row[col_idx] if col_idx < len(data_row) else None
            records.append(
                {
                    "supplier_name": supplier_name,
                    "report_date": report_date,
                    "department": department,
                    "sub_department": sub_department,
                    "class": cls,
                    "item_id": item_id,
                    "item_name": item_name,
                    "grade": grade,
                    "state": state,
                    "status": str(status_raw).strip() if status_raw is not None else None,
                }
            )

    return pl.DataFrame(records, schema=schema) if records else pl.DataFrame(schema=schema)
