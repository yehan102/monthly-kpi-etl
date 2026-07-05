# kpi.duckdb — Schema Mind Map

> Generated 2026-06-25. Use this as the basis for normalisation planning.

---

## Mind Map

```mermaid
mindmap
  root((kpi.duckdb))
    SHARED CONTEXT
      supplier_name
        filing entity
        denormalised into every table
      report_date
        date of the monthly KPI file
        denormalised into every table
    TIMESERIES
      kpi_timeseries
        31 152 rows
        metric
          11 distinct values
          GMROI · GP $ · GP %
          No. of Gaps · SOH $
          Sales $ · Stock Loss %
          Stockturn · WOH
        year  int
        month varchar
          not a proper DATE
        value  double
    BY DIMENSION
      kpi_by_state
        15 610 rows
        period  5 values
          CURRENT FYTD
          LAST FYTD
          LAST MONTH TY
          LAST MONTH LY
          GROWTH
        dimension = state code
          ACT NSW NT QLD SA TAS VIC WA
          NI SI NQ  NZ regions
        kpi  14 values
        value  double
      kpi_by_dept
        5 810 rows
        period  same 5 values
        dimension = dept name
          prefixed 300 xxxxxx
        kpi  same 14 values
        value  double
      kpi_by_supplier
        3 080 rows
        period  same 5 values
        dimension = supplier_id + name
          format  XXXXX - NAME
        kpi  same 14 values
        value  double
      kpi_by_store
        343 288 rows  largest
        period  same 5 values
        state  code
        store_id  int
        store_name  varchar
        kpi  same 14 values
        value  double
    ITEM CATALOGUE
      kpi_by_item
        217 836 rows
        department  varchar
        sub_department  varchar
        class  varchar
          3-level product hierarchy
        item_id  varchar
        item_name  varchar
        grade  varchar
        state  code  per-state rows
        status  18 distinct values
          Live · New · Trial
          OOS · De-Ranged · Deleted
          Closed · Archived · CSO
          Isolation · Promotion
          Restricted · Suspended
          Withdrawal · Quit S1 S2 S3
        NO value column
          purely a catalogue snapshot
```

---

## Key Observations

### 1  Structural inconsistency — `metric` vs `kpi`
`kpi_timeseries` calls the KPI name column **`metric`**; every other table calls it **`kpi`**.  
Both are free-text strings with different vocabularies (11 vs 14 distinct values).  
Before normalising, decide whether these overlap and should share a `dim_kpi` table.

### 2  `kpi_timeseries` has no proper period date
`year` (int) + `month` (varchar, e.g. `"Apr"`) instead of a date column.  
The other tables use `report_date` (date) + a `period` string.  
Normalisation target: add a derived `period_date` column or align to a `dim_calendar` table.

### 3  `kpi_by_state`, `kpi_by_dept`, `kpi_by_supplier` share an identical schema
All three are `(supplier_name, report_date, period, dimension, kpi, value)` — only the *meaning* of `dimension` differs.  
Could be merged into a single `fact_kpi_by_dimension` table with a `dimension_type` discriminator, or kept separate with proper dimension FKs.

### 4  `kpi_by_store` embeds `state + store_id + store_name`
`store_id` is an integer key that could anchor a `dim_store` table.  
`state` in this table maps to the same codes used in `kpi_by_state`.

### 5  `kpi_by_item` is a *catalogue/status snapshot*, not a fact table
No numeric value column. Each row = one item × one state × one report month.  
`department / sub_department / class` is a 3-level hierarchy — normalisation candidate: `dim_product_hierarchy`.

### 6  `supplier_name` is the only supplier key everywhere
No `supplier_id` column. `kpi_by_supplier.dimension` encodes `{org_id} - {NAME}` and could be the canonical supplier key.

---

## Proposed Normalisation Targets

| Dimension Table | Source Column(s) | Used By |
|---|---|---|
| `dim_supplier` | `supplier_name` | all 6 tables |
| `dim_kpi` | `metric` / `kpi` | all 6 tables |
| `dim_period` | `period` string | kpi_by_* |
| `dim_calendar` | `year` + `month` / `report_date` | all 6 tables |
| `dim_state` | `state` / `dimension` in kpi_by_state | kpi_by_state, kpi_by_store, kpi_by_item |
| `dim_department` | `dimension` in kpi_by_dept | kpi_by_dept, kpi_by_item |
| `dim_store` | `store_id`, `store_name`, `state` | kpi_by_store |
| `dim_item` | `item_id`, `item_name`, `grade`, hierarchy | kpi_by_item |
| `dim_product_hierarchy` | `department`, `sub_department`, `class` | kpi_by_item |

---

## Row Counts

| Table | Rows |
|---|---|
| kpi_timeseries | 31 152 |
| kpi_by_state | 15 610 |
| kpi_by_dept | 5 810 |
| kpi_by_supplier | 3 080 |
| kpi_by_store | 343 288 |
| kpi_by_item | 217 836 |
| **Total** | **616 776** |
