def fix_column_names_and_schema__inventory(df: pl.DataFrame) -> pl.DataFrame:
    """
    Transform the dataframe to match the ClickHouse schema requirements.

    Args:
        df (pl.DataFrame): The input dataframe

    Usage:
        inv_csv_files = get_files(WORKING, pattern=".INV.", ext="csv")
        inv_dataframes = read_csv_files_to_dataframes(inv_csv_files, "INV")

    Returns:
        pl.DataFrame: Transformed dataframe matching ClickHouse schema
    """
    # First, rename columns to match target schema
    renamed_df = df.rename(
        {
            "supplier": "supplier_id",
            "item": "item_id",
            "store": "store_id",
            "description": "item_desc",
        }
    )

    # Convert wk_start to a proper Date type
    # Assuming wk_start is in YYYYMMDD format as Int64
    transformed_df = renamed_df.with_columns(
        [
            pl.col("wk_start")
            .cast(pl.Utf8)
            .str.strptime(pl.Date, format="%Y%m%d")
            .alias("wk_start")
        ]
    )

    # Convert numeric string columns to appropriate numeric types
    # First convert to float, then to integer to handle decimal strings like "1.00"
    numeric_conversions = [
        pl.col("total_received_units").cast(pl.Float64).cast(pl.Int32),
        pl.col("total_order_units").cast(pl.Float64).cast(pl.Int32),
        pl.col("total_received_value").cast(pl.Float64),
        pl.col("total_order_value").cast(pl.Float64),
    ]

    # Cast other columns to match target schema
    type_conversions = [
        pl.col("item_id").cast(pl.UInt32),
        pl.col("store_id").cast(pl.UInt16),
        pl.col("units_sold").cast(pl.Int32),
        pl.col("sales_value").cast(pl.Float32),
        pl.col("cost").cast(pl.Float32),
        pl.col("gp_dollar").cast(pl.Float32),
        pl.col("soh").cast(pl.Int32),
        pl.col("inv_min").cast(pl.Int32),
        pl.col("inv_max").cast(pl.Int32),
    ]

    # Apply all transformations
    transformed_df = transformed_df.with_columns(numeric_conversions + type_conversions)

    # Add sum_of_soh column if needed
    transformed_df = transformed_df.with_columns([pl.col("soh").alias("sum_of_soh")])

    return transformed_df
