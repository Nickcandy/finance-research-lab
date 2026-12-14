"""Crypto daily candles from a public exchange API via ccxt.

ccxt ignores the ``https_proxy`` environment variable, so it is passed explicitly when set.
Only *completed* UTC days are kept: today's still-forming candle is dropped.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime

import pandas as pd

from . import BAR_COLUMNS

DAY_MS = 24 * 60 * 60 * 1000


def make_exchange(name: str):
    import ccxt

    options: dict = {"timeout": 20_000, "enableRateLimit": True}
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    if proxy:
        options["httpsProxy"] = proxy
    return getattr(ccxt, name)(options)


def fetch_crypto_bars(exchange, symbol: str, start: str, *, now: datetime | None = None) -> pd.DataFrame:
    since = exchange.parse8601(f"{start}T00:00:00Z")
    today_start = int(
        (now or datetime.now(UTC)).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        * 1000
    )
    rows: list[list[float]] = []
    while since < today_start:
        batch = exchange.fetch_ohlcv(symbol, "1d", since=since, limit=1000)
        if not batch:
            break
        rows.extend(batch)
        next_since = batch[-1][0] + DAY_MS
        if next_since <= since:
            break
        since = next_since
    if not rows:
        return pd.DataFrame(columns=BAR_COLUMNS)
    frame = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"])
    frame = frame[frame["ts"] < today_start].drop_duplicates("ts")
    frame["date"] = pd.to_datetime(frame["ts"], unit="ms")
    frame["amount"] = frame["volume"] * frame["close"]
    frame["adj_factor"] = 1.0
    return frame[BAR_COLUMNS].sort_values("date").reset_index(drop=True)
