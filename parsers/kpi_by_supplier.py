"""
Parser: kpi_by_supplier

Source sheet: 'By State By Dept By Supplier' (Supplier section)
Output table: kpi_by_supplier

Schema:
    supplier_name  VARCHAR
    report_date    DATE
    period         VARCHAR
    dimension      VARCHAR   (supplier code+name, e.g. 'HAR005 - JAMES HARDIE ...')
    kpi            VARCHAR
    value          DOUBLE

Delegates to parsers.utils.parse_state_dept_supplier_sheet which parses
all three sections in a single sheet read, then returns only the 'supplier' slice.
"""
from pathlib import Path

import polars as pl

from parsers.utils import parse_state_dept_supplier_sheet


def parse(path: Path) -> pl.DataFrame:
    """Parse the Supplier section of 'By State By Dept By Supplier'."""
    return parse_state_dept_supplier_sheet(path)["supplier"]
