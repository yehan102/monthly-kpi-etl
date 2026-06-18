"""
Parser: kpi_by_state

Source sheet: 'By State By Dept By Supplier' (State section)
Output table: kpi_by_state

Schema:
    supplier_name  VARCHAR
    report_date    DATE
    period         VARCHAR
    dimension      VARCHAR   (state name)
    kpi            VARCHAR
    value          DOUBLE

Delegates to parsers.utils.parse_state_dept_supplier_sheet which parses
all three sections in a single sheet read, then returns only the 'state' slice.
"""
from pathlib import Path

import polars as pl

from parsers.utils import parse_state_dept_supplier_sheet


def parse(path: Path) -> pl.DataFrame:
    """Parse the State section of 'By State By Dept By Supplier'."""
    return parse_state_dept_supplier_sheet(path)["state"]
