"""Daily K-line history (forward-adjusted) for technical analysis.

BaoStock is the primary source for SH/SZ; AkShare covers BJ symbols and BaoStock failures.
Bars are cached per symbol and refreshed after the 15:00 close, so an intraday fetch is not
reused once the day's final bar is available.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from .timeutil import SHANGHAI, atomic_write_json, read_json_or_none, shanghai_now

logger = logging.getLogger(__name__)
DEFAULT_PRICE_CACHE = "data/price_cache"


@dataclass(frozen=True)
class DailyBar:
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    amount: float
    pct_chg: float | None


BarFetcher = Callable[[str, int], list[DailyBar]]


def load_daily_bars(
    symbol: str,
    days: int = 500,
    *,
    cache_dir: str | Path = DEFAULT_PRICE_CACHE,
    fetchers: tuple[BarFetcher, ...] | None = None,
    now: datetime | None = None,
) -> list[DailyBar]:
    """Return up to `days` calendar days of daily bars, oldest first."""

    symbol = normalize_symbol(symbol)
    current = now or shanghai_now()
    path = Path(cache_dir) / f"{symbol.replace('.', '_')}.json"
    cached = read_json_or_none(path)
    if isinstance(cached, dict) and _cache_is_fresh(cached, days, current):
        return [DailyBar(**row) for row in cached.get("bars", [])]

    errors: list[str] = []
    for fetch in fetchers or _default_fetchers(symbol):
        try:
            bars = fetch(symbol, days)
        except Exception as exc:  # noqa: BLE001 - try the next provider
            errors.append(f"{getattr(fetch, '__name__', 'provider')}: {exc}")
            logger.warning("daily bars provider failed for %s: %s", symbol, exc)
            continue
        if bars:
            bars.sort(key=lambda bar: bar.date)
            atomic_write_json(
                path,
                {
                    "symbol": symbol,
                    "days": days,
                    "fetched_at": current.isoformat(timespec="seconds"),
                    "bars": [asdict(bar) for bar in bars],
                },
            )
            return bars
        errors.append(f"{getattr(fetch, '__name__', 'provider')}: no data")
    if isinstance(cached, dict) and cached.get("bars"):
        logger.warning("using stale daily bars for %s", symbol)
        return [DailyBar(**row) for row in cached["bars"]]
    raise RuntimeError(f"no daily bars for {symbol}: " + "; ".join(errors))


def normalize_symbol(symbol: str) -> str:
    value = symbol.strip().upper()
    if "." in value:
        return value
    if value.startswith(("6", "9")):
        return f"{value}.SH"
    if value.startswith(("4", "8")):
        return f"{value}.BJ"
    return f"{value}.SZ"


def _cache_is_fresh(cached: dict[str, Any], days: int, now: datetime) -> bool:
    """Fresh if fetched after the most recent session close (weekday 15:30 Shanghai).

    Exchange holidays are not modelled; on those days we just refetch, which is harmless.
    """

    try:
        fetched = datetime.fromisoformat(str(cached["fetched_at"]))
    except (KeyError, ValueError):
        return False
    if int(cached.get("days", 0)) < days:
        return False
    fetched = fetched.astimezone(SHANGHAI) if fetched.tzinfo else fetched.replace(tzinfo=SHANGHAI)
    return fetched >= last_session_close(now)


def last_session_close(now: datetime) -> datetime:
    now = now.astimezone(SHANGHAI) if now.tzinfo else now.replace(tzinfo=SHANGHAI)
    candidate = now.replace(hour=15, minute=30, second=0, microsecond=0)
    if candidate > now:
        candidate -= timedelta(days=1)
    while candidate.weekday() >= 5:
        candidate -= timedelta(days=1)
    return candidate


def _default_fetchers(symbol: str) -> tuple[BarFetcher, ...]:
    if symbol.endswith(".BJ"):
        return (fetch_akshare_bars,)
    return (fetch_baostock_bars, fetch_akshare_bars)


def fetch_baostock_bars(symbol: str, days: int) -> list[DailyBar]:
    from .baostock_market import (
        _BAOSTOCK_LOCK,
        _baostock,
        _baostock_symbol,
        _query_rows,
        _raise_baostock_error,
    )

    bs = _baostock()
    end = shanghai_now().date()
    start = end - timedelta(days=days)
    fields = "date,open,high,low,close,volume,amount,pctChg"
    with _BAOSTOCK_LOCK:
        login = bs.login()
        try:
            _raise_baostock_error(login, "login")
            query = bs.query_history_k_data_plus(
                _baostock_symbol(symbol),
                fields,
                start_date=start.isoformat(),
                end_date=end.isoformat(),
                frequency="d",
                adjustflag="2",
            )
            _raise_baostock_error(query, "history query")
            rows = _query_rows(query)
        finally:
            bs.logout()
    bars = []
    for row in rows:
        bar = _bar(
            row.get("date", ""),
            row.get("open"),
            row.get("high"),
            row.get("low"),
            row.get("close"),
            row.get("volume"),
            row.get("amount"),
            row.get("pctChg"),
        )
        if bar is not None:
            bars.append(bar)
    return bars


def fetch_akshare_bars(symbol: str, days: int) -> list[DailyBar]:
    from .akshare_evidence import _akshare, _plain_symbol, _records

    ak = _akshare()
    end = shanghai_now().date()
    start = end - timedelta(days=days)
    frame = ak.stock_zh_a_hist_em(
        symbol=_plain_symbol(symbol),
        period="daily",
        start_date=start.strftime("%Y%m%d"),
        end_date=end.strftime("%Y%m%d"),
        adjust="qfq",
    )
    bars = []
    for row in _records(frame):
        bar = _bar(
            str(row.get("日期", ""))[:10],
            row.get("开盘"),
            row.get("最高"),
            row.get("最低"),
            row.get("收盘"),
            row.get("成交量"),
            row.get("成交额"),
            row.get("涨跌幅"),
        )
        if bar is not None:
            bars.append(bar)
    return bars


def _bar(
    date: str,
    open_: Any,
    high: Any,
    low: Any,
    close: Any,
    volume: Any,
    amount: Any,
    pct_chg: Any,
) -> DailyBar | None:
    values = [_float(value) for value in (open_, high, low, close)]
    if not date or any(value is None or value <= 0 for value in values):
        return None  # suspended days come back empty or zero
    return DailyBar(
        date=str(date),
        open=values[0],  # type: ignore[arg-type]
        high=values[1],  # type: ignore[arg-type]
        low=values[2],  # type: ignore[arg-type]
        close=values[3],  # type: ignore[arg-type]
        volume=_float(volume) or 0.0,
        amount=_float(amount) or 0.0,
        pct_chg=_float(pct_chg),
    )


def _float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return None
    try:
        return float(text)
    except ValueError:
        return None
