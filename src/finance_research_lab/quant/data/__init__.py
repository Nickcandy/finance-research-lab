"""Daily bar sources and local Parquet storage.

Stored schema (one Parquet file per symbol): ``date, open, high, low, close, volume, amount,
adj_factor``. Prices are **unadjusted**; ``adj_factor`` turns them into back-adjusted
(后复权) prices, which never change once written, so incremental updates stay consistent.
"""

BAR_COLUMNS = ["date", "open", "high", "low", "close", "volume", "amount", "adj_factor"]
