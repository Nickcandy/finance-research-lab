"""A-share daily bars (indices, ETFs, stocks) from BaoStock.

Two queries per symbol: unadjusted prices (adjustflag=3) and back-adjusted closes
(adjustflag=1); their ratio is stored as ``adj_factor``. Suspended days are dropped.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any

import pandas as pd

from . import BAR_COLUMNS

logger = logging.getLogger(__name__)

_FIELDS = "date,open,high,low,close,volume,amount,tradestatus"


def baostock_code(symbol: str) -> str:
    """``000300.SH`` -> ``sh.000300``."""

    code, _, market = symbol.upper().partition(".")
    if market not in {"SH", "SZ"} or not code.isdigit():
        raise ValueError(f"expected an A-share symbol like 000300.SH, got {symbol!r}")
    return f"{market.lower()}.{code}"


@contextmanager
def baostock_session():
    import baostock as bs

    result = bs.login()
    if result.error_code != "0":
        raise RuntimeError(f"BaoStock login failed: {result.error_msg}")
    try:
        yield bs
    finally:
        bs.logout()


def _query(bs: Any, code: str, start: str, end: str, adjustflag: str, fields: str) -> pd.DataFrame:
    rs = bs.query_history_k_data_plus(
        code, fields, start_date=start, end_date=end, frequency="d", adjustflag=adjustflag
    )
    if rs.error_code != "0":
        raise RuntimeError(f"BaoStock {code}: {rs.error_msg}")
    rows = []
    while rs.next():
        rows.append(rs.get_row_data())
    return pd.DataFrame(rows, columns=rs.fields)


def fetch_a_share_bars(bs: Any, symbol: str, start: str, end: str, *, adjusted: bool = True) -> pd.DataFrame:
    """Return bars in the stored schema, oldest first. ``bs`` comes from :func:`baostock_session`."""

    code = baostock_code(symbol)
    raw = _query(bs, code, start, end, "3", _FIELDS)
    if raw.empty:
        return pd.DataFrame(columns=BAR_COLUMNS)
    for col in ["open", "high", "low", "close", "volume", "amount"]:
        raw[col] = pd.to_numeric(raw[col], errors="coerce")
    raw = raw[(raw["tradestatus"] == "1") & (raw["close"] > 0)].copy()
    raw["date"] = pd.to_datetime(raw["date"])
    if adjusted:
        adj = _query(bs, code, start, end, "1", "date,close")
        adj["date"] = pd.to_datetime(adj["date"])
        adj["adj_close"] = pd.to_numeric(adj["close"], errors="coerce")
        raw = raw.merge(adj[["date", "adj_close"]], on="date", how="left")
        raw["adj_factor"] = (raw["adj_close"] / raw["close"]).where(raw["adj_close"] > 0)
        raw["adj_factor"] = raw["adj_factor"].ffill().fillna(1.0)
    else:
        raw["adj_factor"] = 1.0
    return raw[BAR_COLUMNS].sort_values("date").reset_index(drop=True)
