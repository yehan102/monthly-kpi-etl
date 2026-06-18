"""
Parser: kpi_by_dept

Source sheet: 'By State By Dept By Supplier' (Department section)
Output table: kpi_by_dept

Schema:
    supplier_name  VARCHAR
    report_date    DATE
    period         VARCHAR
    dimension      VARCHAR   (department name)
    kpi            VARCHAR
    value          DOUBLE

Delegates to parsers.utils.parse_state_dept_supplier_sheet which parses
all three sections in a single sheet read, then returns only the 'dept' slice.
"""
from pathlib import Path

import polars as pl

from parsers.utils import parse_state_dept_supplier_sheet


def parse(path: Path) -> pl.DataFrame:
    """Parse the Department section of 'By State By Dept By Supplier'."""
    return parse_state_dept_supplier_sheet(path)["dept"]
