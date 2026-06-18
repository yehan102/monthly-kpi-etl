# Monthly KPI ETL — Sub-tasks for Yehan

**Goal:** Parse monthly KPI xlsx reports → normalised flat CSVs → DuckDB tables (validate in DuckDB first, Postgres later).

Follows the same two-phase pattern as the weekly pipeline:
- **prepare phase** → xlsx sheet parsers → flat CSVs in working directory
- **transform phase** → DuckDB SQL loads CSVs → typed tables → parquet

---

## Context: File structure

Each monthly KPI file is named like:
```
{id}.{SUPPLIER NAME}.KPI.{YYYYMM}.xlsx
```
e.g. `9377778051703.JAMES HARDIE AUSTRALIA P.L.KPI.202605.xlsx`

The file has 4 data sheets (2 are hidden/internal, skip them):

| Sheet | Shape (JH example) | Output table |
|---|---|---|
| Graphs | 96 rows × 16 cols | `kpi_timeseries` |
| By State By Dept By Supplier | 28 rows × 36 cols | `kpi_by_state`, `kpi_by_dept`, `kpi_by_supplier` |
| By Store | 378 rows × 24 cols | `kpi_by_store` |
| By Item | 286 rows × 37 cols | `kpi_by_item` |

---

## Task 1 — Create `prepare/kpi_parsers.py`

Create a new file `prepare/kpi_parsers.py` with one function per sheet. Each function takes a `Path` to the xlsx file and returns a `pl.DataFrame` (Polars). Use `openpyxl` to read the raw sheet (already a project dependency).

Metadata to extract from the filename for every output row:
```python
# From: "9377778051703.JAMES HARDIE AUSTRALIA P.L.KPI.202605.xlsx"
supplier_name = parts[1]          # "JAMES HARDIE AUSTRALIA P.L"
report_date   = parts[-1][:6]     # "202605" → parse as date 2026-05-01
```

---

### 1a — `parse_graphs(path: Path) -> pl.DataFrame`

**What the sheet looks like:**

Five metric blocks stacked vertically, each separated by 2 blank rows:
```
Row 5:  SALES  | Jul | Aug | Sep | Oct | Nov | Dec | Jan | Feb | Mar | Apr | May | Jun | YTD | Total
Row 6:  2024   | val | val | ...
Row 7:  2025   | val | val | ...
Row 8:  2026   | val | val | ...
Row 9:  Growth TY vs LY | val | ...   ← skip this row, it's derived
(blank)
(blank)
Row 13: GP $   | Jul | ...           ← next block starts here
...
```

Metrics in order: `Sales $`, `GP $`, `GP %`, `SOH $`, `GMROI`

**Algorithm:**

1. Load sheet with `openpyxl`, iterate rows.
2. Detect block start: a row where col A matches one of the 5 metric names (case-insensitive strip).
3. Next row after the metric name row is the month header (`Jul`, `Aug`, ..., `YTD`, `Total`).
4. Collect the next rows where col A is a year integer (2024, 2025, 2026). Stop when col A is blank or `Growth`.
5. For each year row, melt months into long format.
6. Skip `YTD` and `Total` columns — these are derived. Only load monthly values Jul–Jun.

**Output schema:**
```
supplier_name  VARCHAR
report_date    DATE       -- first day of report month, e.g. 2026-05-01
metric         VARCHAR    -- 'Sales $', 'GP $', 'GP %', 'SOH $', 'GMROI'
year           INTEGER    -- 2024, 2025, 2026
month          VARCHAR    -- 'Jul', 'Aug', ..., 'Jun'
value          DOUBLE
```

---

### 1b — `parse_by_state_dept_supplier(path: Path) -> dict[str, pl.DataFrame]`

Returns `{"state": df, "dept": df, "supplier": df}`.

**What the sheet looks like:**

Three pivot tables stacked in one sheet, each with its own header row:
```
Row 5:  (blank) | CURRENT FYTD | ... | LAST MONTH TY | ...   ← period header (merged cells)
Row 6:  State   | Sales $ | Sales Qty | COGS | GP $ | GP % | SOH $ | SOH Qty | ...  ← col headers
Row 7:  NSW     | val | val | ...
...
Row 16: Total   | val | val | ...
Row 17: (blank)
Row 18: Department | Sales $ | ...   ← col headers for dept block
Row 19: 300 BUILDING MATERIALS | ...
...
Row 22: Total   | val | val | ...
Row 23: (blank)
Row 24: Supplier | Sales $ | ...    ← col headers for supplier block
Row 25: HAR005 - JAMES HARDIE | ...
...
```

**Algorithm:**

1. Scan rows. A row is a section header when col A is one of: `"State"`, `"Department"`, `"Supplier"`.
2. The row _above_ each section header contains the period labels (`CURRENT FYTD`, `LAST MONTH TY`). Read merged cell values to determine which column index each period starts at.
   - Simpler fallback: the first 14 KPI columns (B–O) are FYTD, the next 14 (P–AC) are Last Month. Verify this holds for both sample files before hardcoding.
3. For each section, read data rows until the next blank row or next section header.
4. Skip `Total` rows.
5. For each row, emit one record per (period × kpi) — melt from wide to long.

**KPI columns (14 per period):**
`Sales $`, `Sales Qty`, `COGS`, `GP $`, `GP %`, `SOH $`, `SOH Qty`, `3 & 4 Gaps`, `R12 GMROI`, `R2 GMROI`, `Stockturn`, `R12 WOH`, `R2 WOH`, `R12 SL %`

**Output schema (same for all three):**
```
supplier_name    VARCHAR
report_date      DATE
period           VARCHAR    -- 'FYTD' or 'Last Month'
dimension        VARCHAR    -- state name, dept name, or supplier code+name
kpi              VARCHAR    -- 'Sales $', 'GP $', etc.
value            DOUBLE
```

---

### 1c — `parse_by_store(path: Path) -> pl.DataFrame`

**What the sheet looks like:**

```
Row 5:  (blank) | (blank) | CURRENT FYTD | ... | LAST MONTH TY | ...
Row 6:  State   | Location | Sales $ | Sales Qty | COGS | GP $ | GP % | SOH $ | ...
Row 7:  QLD     | 8092 - Narangba Trading | val | val | ...
...
```

Clean tabular structure. Row 5 is the period header, Row 6 is column headers, data starts Row 7.

**Algorithm:**

1. Read row 5 to detect FYTD/Last Month column split index (same merged-cell logic as 1b, or fallback split).
2. Read row 6 for column names.
3. Parse data rows until end of sheet. Skip blank rows.
4. Parse `Location` column: `"8092 - Narangba Trading"` → `store_id=8092`, `store_name="Narangba Trading"`.
5. Melt KPI columns to long format, tagging each with its period.

**Output schema:**
```
supplier_name    VARCHAR
report_date      DATE
period           VARCHAR    -- 'FYTD' or 'Last Month'
state            VARCHAR
store_id         INTEGER
store_name       VARCHAR
kpi              VARCHAR
value            DOUBLE
```

---

### 1d — `parse_by_item(path: Path) -> pl.DataFrame`

**What the sheet looks like:**

```
Row 6:  Department | Sub Department | Class | Item | (Item Name) | Item Retail Grade | ACT | NQ | NSW | NT | QLD | SA | TAS | VIC | WA | ...
Row 7:  300 BUILDING MATERIALS | 400 FIBRECEMENT... | 500 EXTERIOR... | 0710203 | FC WEATHERBOARD LINE | D | Live | Live | Live | ...
```

Wide format: one row per SKU, state columns contain `Live`, `Restricted`, `Quit (S3)`.

**Algorithm:**

1. Find header row by scanning for col A = `"Department"`.
2. Identify state columns (everything after `Item Retail Grade`).
3. For each data row, emit one record per state (unpivot states).
4. Skip rows where item_id is blank.

**Output schema:**
```
supplier_name    VARCHAR
report_date      DATE
department       VARCHAR
sub_department   VARCHAR
class            VARCHAR
item_id          VARCHAR
item_name        VARCHAR
grade            VARCHAR
state            VARCHAR
status           VARCHAR    -- 'Live', 'Restricted', 'Quit (S3)'
```

---

## Task 2 — Add `convert_kpi_files_to_csv()` in `prepare/excel_to_csv.py`

Wire all four parsers into a single function that processes all KPI files in the working directory.

```python
# prepare/excel_to_csv.py

from prepare.kpi_parsers import (
    parse_graphs,
    parse_by_state_dept_supplier,
    parse_by_store,
    parse_by_item,
)

def convert_kpi_files_to_csv(working_directory: Path):
    kpi_files = get_files(working_directory, pattern="KPI", ext="xlsx")
    for file in tqdm(kpi_files):
        stem = file.stem  # e.g. "9377778051703.JAMES HARDIE AUSTRALIA P.L.KPI.202605"

        parse_graphs(file).write_csv(
            file.parent / f"{stem}.kpi_timeseries.csv"
        )

        sections = parse_by_state_dept_supplier(file)
        sections["state"].write_csv(file.parent / f"{stem}.kpi_by_state.csv")
        sections["dept"].write_csv(file.parent / f"{stem}.kpi_by_dept.csv")
        sections["supplier"].write_csv(file.parent / f"{stem}.kpi_by_supplier.csv")

        parse_by_store(file).write_csv(
            file.parent / f"{stem}.kpi_by_store.csv"
        )
        parse_by_item(file).write_csv(
            file.parent / f"{stem}.kpi_by_item.csv"
        )
```

---

## Task 3 — Create `transform/kpi.py`

Follow the same pattern as `transform/gap.py` and `transform/tsr.py`.

One function per output table. Each reads `**/*kpi_{table_name}*.csv` from the working directory and loads into DuckDB with typed columns.

```python
# transform/kpi.py

def load_kpi_timeseries(con: duckdb.DuckDBPyConnection, output_dir: Path): ...
def load_kpi_by_state(con: duckdb.DuckDBPyConnection, output_dir: Path): ...
def load_kpi_by_dept(con: duckdb.DuckDBPyConnection, output_dir: Path): ...
def load_kpi_by_supplier(con: duckdb.DuckDBPyConnection, output_dir: Path): ...
def load_kpi_by_store(con: duckdb.DuckDBPyConnection, output_dir: Path): ...
def load_kpi_by_item(con: duckdb.DuckDBPyConnection, output_dir: Path): ...
```

**DuckDB target schemas:**

```sql
-- kpi_timeseries
CREATE TABLE kpi_timeseries (
    supplier_name  VARCHAR,
    report_date    DATE,
    metric         VARCHAR,
    year           INTEGER,
    month          VARCHAR,
    value          DOUBLE
);

-- kpi_by_state / kpi_by_dept / kpi_by_supplier (same shape)
CREATE TABLE kpi_by_state (
    supplier_name  VARCHAR,
    report_date    DATE,
    period         VARCHAR,   -- 'FYTD' or 'Last Month'
    dimension      VARCHAR,
    kpi            VARCHAR,
    value          DOUBLE
);

-- kpi_by_store
CREATE TABLE kpi_by_store (
    supplier_name  VARCHAR,
    report_date    DATE,
    period         VARCHAR,
    state          VARCHAR,
    store_id       INTEGER,
    store_name     VARCHAR,
    kpi            VARCHAR,
    value          DOUBLE
);

-- kpi_by_item
CREATE TABLE kpi_by_item (
    supplier_name  VARCHAR,
    report_date    DATE,
    department     VARCHAR,
    sub_department VARCHAR,
    class          VARCHAR,
    item_id        VARCHAR,
    item_name      VARCHAR,
    grade          VARCHAR,
    state          VARCHAR,
    status         VARCHAR
);
```

Save each as parquet too via `save_parquet()` (already in `transform/utils.py`).

---

## Task 4 — Wire into `main.py`

```python
# In prepare():
convert_kpi_files_to_csv(WORKING)

# In transform():
from transform.kpi import (
    load_kpi_timeseries, load_kpi_by_state, load_kpi_by_dept,
    load_kpi_by_supplier, load_kpi_by_store, load_kpi_by_item,
)

with duckdb.connect(DB_PATH) as con:
    # existing...
    print("Loading KPI files into DuckDB")
    load_kpi_timeseries(con, DERIVED)
    load_kpi_by_state(con, DERIVED)
    load_kpi_by_dept(con, DERIVED)
    load_kpi_by_supplier(con, DERIVED)
    load_kpi_by_store(con, DERIVED)
    load_kpi_by_item(con, DERIVED)
```

---

## Task 5 — Validate DuckDB output

Before any Postgres work, run these checks against the DuckDB file:

```python
import duckdb
con = duckdb.connect("data/derived/all.duckdb")

# Row counts should be non-zero for each loaded file
con.sql("SELECT supplier_name, report_date, COUNT(*) FROM kpi_timeseries GROUP BY ALL").show()
con.sql("SELECT supplier_name, report_date, COUNT(*) FROM kpi_by_store GROUP BY ALL").show()

# Spot-check: Sales $ for James Hardie May 2026 FYTD should be ~186M
con.sql("""
    SELECT dimension, value
    FROM kpi_by_state
    WHERE supplier_name ILIKE '%james hardie%'
      AND report_date = '2026-05-01'
      AND kpi = 'Sales $'
      AND period = 'FYTD'
      AND dimension = 'Total'
""").show()
# Expected: ~186,456,127

# Check no nulls in key columns
con.sql("SELECT COUNT(*) FROM kpi_timeseries WHERE metric IS NULL OR value IS NULL").show()
```

---

## Edge cases to handle

- **`Growth TY vs LY` rows** in Graphs — skip, they're derived.
- **`Total` rows** in By State/Dept/Supplier — skip, or flag and exclude.
- **Merged cells** in period header row — openpyxl reads merged cell value only on the first cell of the merge; other cells in the merged range return `None`. Scan for last non-None value to determine period split column.
- **Different row counts per client** — all parsers must use header detection, not hardcoded row offsets.
- **`Quit (S3)` status** in By Item — contains parentheses and spaces, store as-is.
- **Missing months** (e.g. `Jun 2026` is blank in the current month's report) — `value` will be `None`/`null`, that's fine, load as NULL.

---

## Notes

- Do **not** add a `supplier_id` column yet — the KPI files don't have a clean supplier code in the same format as TSR/GAP. Use `supplier_name` from the filename. Normalise later when Postgres schema is designed.
- The `By Supplier` sub-table in the sheet has supplier codes like `HAR005 - JAMES HARDIE...`. Parse these the same way as `Location` in By Store: split on ` - ` to get code and name.
- `report_date` should always be the first day of the report month: `YYYYMM` → `YYYY-MM-01`.
