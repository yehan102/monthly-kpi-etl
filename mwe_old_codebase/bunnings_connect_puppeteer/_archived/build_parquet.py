import duckdb
import polars as pl


inventory_schema = pl.Schema(
    [
        ("supplier_id", pl.String),
        ("wk_start", pl.Datetime),
        ("item_id", pl.UInt32),
        ("store_id", pl.UInt16),
        ("department", pl.String),
        ("sub_department", pl.String),
        ("class", pl.String),
        ("sub_class", pl.String),
        ("item_desc", pl.String),
        ("status", pl.String),
        ("state", pl.String),
        ("store_name", pl.String),
        ("units_sold", pl.Int32),
        ("sales_value", pl.Float32),
        ("cost", pl.Float32),
        ("gp_dollar", pl.Float32),
        ("soh", pl.Int32),
        ("soh_value", pl.Float64),
        ("ebs_grade", pl.String),
        ("asr_planner_cd", pl.String),
        ("inv_min", pl.Int32),
        ("inv_max", pl.Int32),
        ("ranged_day_count", pl.String),
        ("instock_day_count", pl.String),
        ("age_stock_band", pl.String),
        ("age_stock", pl.String),
        ("total_order_units", pl.Int32),
        ("total_received_value", pl.Float64),
        ("total_order_value", pl.Float64),
        ("sum_of_soh", pl.Int32),
        ("total_received_units", pl.Int32),
    ]
)


gap_schema = pl.Schema(
    [
        ("date", pl.Datetime(time_unit="ms", time_zone=None)),
        ("supplier_id", pl.String),
        ("supplier_name", pl.String),
        ("store_id", pl.UInt16),
        ("store_name", pl.String),
        ("outstanding_po_details", pl.String),
        ("operations_region", pl.String),
        ("location_type", pl.String),
        ("department", pl.String),
        ("sub_department", pl.String),
        ("class", pl.String),
        ("min_stock_level_qty", pl.UInt16),
        ("max_stock_level_qty", pl.UInt16),
        ("item_id", pl.UInt32),
        ("item_desc", pl.String),
        ("item_grade", pl.String),
        ("item_status", pl.String),
        ("gap_check_reason", pl.String),
        ("total_soh_qty", pl.UInt16),
        ("top_stock_soh_qty", pl.UInt16),
        ("sales_qty_last_30_days", pl.Int16),
        ("cos_soh_qty", pl.Int16),
    ]
)


tsr = pl.Schema(
    [
        ("date", pl.Datetime(time_zone=None)),
        ("supplier_id", pl.String),
        ("supplier_name", pl.String),
        ("model_warehouse_state", pl.String),
        ("store_id", pl.UInt16),
        ("store_name", pl.String),
        ("department", pl.String),
        ("sub_department", pl.String),
        ("class", pl.String),
        ("item_id", pl.UInt32),
        ("item_desc", pl.String),
        ("item_retail_grade", pl.String),
        ("item_status", pl.String),
        ("inventory_locator", pl.String),
        ("soh_qty_top_stock", pl.UInt16),
        ("soh_unit_cost_top_stock", pl.Float32),
        ("soh_top_stock", pl.Float64),
        ("department_group", pl.String),
        ("sub_department_group", pl.String),
        ("class_group", pl.String),
        ("item_group_number", pl.String),
        ("item_group_desc", pl.String),
    ]
)

tsr_columns = [
    "Supplier Code",
    "Supplier Desc",
    "Model Warehouse State",
    "Location Number",
    "Location Desc",
    "Department",
    "Sub Department",
    "Class",
    "Item Number",
    "Item Desc",
    "Item Retail Grade",
    "Item Status",
    "Inventory Locator",
    "SOH Qty (Top Stock)",
    "SOH Unit Cost (Top Stock)",
    "SOH $ (Top Stock)",
]


pl.read_csv(
    "/home/ryan/work/gforce/Projects/Pipeline/bunnings_connect_puppeteer/data/working/2025/05-May/Apex_Tools_9377778027203/action_reports/9377778027203.COO003.TSR.20250421/9377778027203.COO003.TSR.20250421/9377778027203.APEX TOOL GROUP PTY LTD.TSR.20250421.csv"
).columns
