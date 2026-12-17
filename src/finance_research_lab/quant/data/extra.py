"""Factor inputs beyond daily bars: sentiment, valuation, fundamentals, crypto derivatives.

Every dataset is stored under ``data/quant/extra/<dataset>/<key>.parquet`` with a ``date``
column (the day the value became known, so research code can join on it without looking
ahead). Updates are upserts: new rows replace old rows with the same key columns.

==========================  ===========  ==================================================
dataset                     key          source / notes
==========================  ===========  ==================================================
``a_share_turnover``        600519.SH    Sina daily: turnover (fraction of float), float
                                         shares. Sentiment input.
``a_share_valuation``       600519.SH    Eastmoney datacenter: PE(TTM), PB, PS, PCF, market
                                         cap. History starts around 2018.
``a_share_fundamentals``    2026Q3       Eastmoney 业绩报表, all A-shares for one report
                                         period. ``date`` = announcement date (point in time).
``a_share_margin``          market       融资融券 account summary, whole market, since 2012.
``a_share_limit``           market       Daily counts of limit-up / broken / limit-down stocks
                                         and the longest limit-up streak, completed days only.
                                         The source keeps about three weeks, so history
                                         accumulates from the first run: update at least weekly.
``crypto_funding``          BTC/USDT     Binance USDⓈ-M perpetual funding rates (every 8h).
``crypto_open_interest``    BTC/USDT     Binance perpetual open interest, daily. The source
                                         only serves ~30 days, so history accumulates.
``crypto_fear_greed``       market       alternative.me Fear & Greed index, since 2018.
==========================  ===========  ==================================================

Caveats worth remembering when building factors:

* The stock pool is the **current** index membership, so backtests over it have
  survivorship bias (delisted and removed stocks are missing).
* Eastmoney rate-limits aggressive clients (``Push2RateLimitError``); per-stock loops sleep
  between requests and the bulk datasets avoid the push2 quote servers entirely.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from .store import DEFAULT_DATA_DIR

logger = logging.getLogger(__name__)

A_SHARE_DATASETS = (
    "a_share_turnover",
    "a_share_valuation",
    "a_share_fundamentals",
    "a_share_margin",
    "a_share_limit",
)
CRYPTO_DATASETS = ("crypto_funding", "crypto_open_interest", "crypto_fear_greed")
DATASETS = A_SHARE_DATASETS + CRYPTO_DATASETS
MARKET_KEY = "market"

# Datasets keyed by something other than a single date column.
KEY_COLUMNS = {"a_share_fundamentals": ["code"], "crypto_funding": ["time"]}


# --- storage -------------------------------------------------------------------------------


def extra_path(dataset: str, key: str, data_dir: str | Path = DEFAULT_DATA_DIR) -> Path:
    safe = key.upper().replace("/", "-").replace(".", "_")
    return Path(data_dir) / "extra" / dataset / f"{safe}.parquet"


def read_extra(
    dataset: str, key: str = MARKET_KEY, data_dir: str | Path = DEFAULT_DATA_DIR
) -> pd.DataFrame:
    path = extra_path(dataset, key, data_dir)
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


def upsert_extra(
    dataset: str, key: str, fresh: pd.DataFrame, data_dir: str | Path = DEFAULT_DATA_DIR
) -> tuple[pd.DataFrame, int]:
    """Merge ``fresh`` into the stored table; returns ``(merged, rows_added)``."""

    keys = KEY_COLUMNS.get(dataset, ["date"])
    existing = read_extra(dataset, key, data_dir)
    if fresh.empty:
        return existing, 0
    merged = pd.concat([existing, fresh], ignore_index=True) if not existing.empty else fresh.copy()
    merged = merged.drop_duplicates(keys, keep="last")
    sort_cols = [c for c in ["date", *keys] if c in merged.columns]
    merged = merged.sort_values(list(dict.fromkeys(sort_cols))).reset_index(drop=True)
    path = extra_path(dataset, key, data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    merged.to_parquet(tmp, index=False)
    tmp.replace(path)
    return merged, len(merged) - len(existing)


def list_extra(data_dir: str | Path = DEFAULT_DATA_DIR) -> list[tuple[str, str, int, str, str]]:
    """``(dataset, key, rows, first_date, last_date)`` for everything stored."""

    root = Path(data_dir) / "extra"
    out = []
    for path in sorted(root.glob("*/*.parquet")):
        frame = pd.read_parquet(path)
        dates = pd.to_datetime(frame["date"]) if "date" in frame and len(frame) else None
        first = f"{dates.min():%Y-%m-%d}" if dates is not None else "-"
        last = f"{dates.max():%Y-%m-%d}" if dates is not None else "-"
        out.append((path.parent.name, path.stem, len(frame), first, last))
    return out


# --- A-share transforms (pure functions, unit-tested with fake frames) ---------------------


def ak_code(symbol: str) -> str:
    """``600519.SH`` -> ``600519``."""

    code, _, market = symbol.upper().partition(".")
    if market not in {"SH", "SZ", "BJ"} or not code.isdigit():
        raise ValueError(f"expected an A-share symbol like 600519.SH, got {symbol!r}")
    return code


def sina_code(symbol: str) -> str:
    """``600519.SH`` -> ``sh600519``."""

    code, _, market = symbol.upper().partition(".")
    ak_code(symbol)
    return f"{market.lower()}{code}"


def parse_turnover(raw: pd.DataFrame) -> pd.DataFrame:
    if raw.empty:
        return pd.DataFrame(columns=["date", "turnover", "float_shares", "volume", "amount"])
    out = pd.DataFrame(
        {
            "date": pd.to_datetime(raw["date"]),
            "turnover": pd.to_numeric(raw["turnover"], errors="coerce"),
            "float_shares": pd.to_numeric(raw["outstanding_share"], errors="coerce"),
            "volume": pd.to_numeric(raw["volume"], errors="coerce"),
            "amount": pd.to_numeric(raw["amount"], errors="coerce"),
        }
    )
    return out[out["volume"] > 0].reset_index(drop=True)


_VALUATION_COLUMNS = {
    "数据日期": "date",
    "当日收盘价": "close",
    "总市值": "market_cap",
    "流通市值": "float_market_cap",
    "PE(TTM)": "pe_ttm",
    "PE(静)": "pe_static",
    "市净率": "pb",
    "PEG值": "peg",
    "市现率": "pcf",
    "市销率": "ps",
}


def parse_valuation(raw: pd.DataFrame) -> pd.DataFrame:
    if raw.empty:
        return pd.DataFrame(columns=list(_VALUATION_COLUMNS.values()))
    out = raw[list(_VALUATION_COLUMNS)].rename(columns=_VALUATION_COLUMNS)
    out["date"] = pd.to_datetime(out["date"])
    for col in out.columns.drop("date"):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    return out.reset_index(drop=True)


_FUNDAMENTAL_COLUMNS = {
    "股票代码": "code",
    "股票简称": "name",
    "每股收益": "eps",
    "营业总收入-营业总收入": "revenue",
    "营业总收入-同比增长": "revenue_yoy",
    "营业总收入-季度环比增长": "revenue_qoq",
    "净利润-净利润": "net_profit",
    "净利润-同比增长": "net_profit_yoy",
    "净利润-季度环比增长": "net_profit_qoq",
    "每股净资产": "bvps",
    "净资产收益率": "roe",
    "每股经营现金流量": "ocf_per_share",
    "销售毛利率": "gross_margin",
    "所处行业": "industry",
    "最新公告日期": "date",
}


def report_period(year: int, quarter: int) -> str:
    return f"{year}{['0331', '0630', '0930', '1231'][quarter - 1]}"


def parse_fundamentals(raw: pd.DataFrame, period: str) -> pd.DataFrame:
    """One report period for all stocks. ``date`` is the (latest) announcement date.

    Restated reports move the announcement date later, which is conservative for research.
    """

    if raw.empty:
        return pd.DataFrame(columns=["period", *_FUNDAMENTAL_COLUMNS.values()])
    out = raw[list(_FUNDAMENTAL_COLUMNS)].rename(columns=_FUNDAMENTAL_COLUMNS)
    out.insert(0, "period", pd.Timestamp(period))
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    out["code"] = out["code"].astype(str).str.zfill(6)
    numeric = [c for c in out.columns if c not in {"period", "code", "name", "industry", "date"}]
    for col in numeric:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    return out.dropna(subset=["date"]).reset_index(drop=True)


_MARGIN_COLUMNS = {
    "日期": "date",
    "融资余额": "financing_balance",
    "融券余额": "short_balance",
    "融资买入额": "financing_buy",
    "融券卖出额": "short_sell",
    "有融资融券负债的投资者数量": "investors_with_debt",
    "担保物总价值": "collateral_value",
    "平均维持担保比例": "avg_maintenance_ratio",
}


def parse_margin(raw: pd.DataFrame) -> pd.DataFrame:
    """Whole-market margin summary. Amounts are in 亿元 (100 million CNY) as published."""

    out = raw[list(_MARGIN_COLUMNS)].rename(columns=_MARGIN_COLUMNS)
    out["date"] = pd.to_datetime(out["date"])
    for col in out.columns.drop("date"):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    return out.reset_index(drop=True)


def limit_stats(
    day: date, up: pd.DataFrame, broken: pd.DataFrame, down: pd.DataFrame
) -> pd.DataFrame:
    """One row of market-wide limit statistics for ``day`` (empty if the market was closed)."""

    if up.empty:
        # A trading day without a single limit-up stock does not happen in practice; an empty
        # pool means the market was closed or the day is outside the source's window.
        return pd.DataFrame()
    streak = pd.to_numeric(up.get("连板数", pd.Series(dtype=float)), errors="coerce")
    attempts = len(up) + len(broken)
    return pd.DataFrame(
        [
            {
                "date": pd.Timestamp(day),
                "limit_up": len(up),
                "broken": len(broken),
                "limit_down": len(down),
                "broken_ratio": len(broken) / attempts if attempts else float("nan"),
                "max_streak": int(streak.max()) if len(streak.dropna()) else 0,
                "streak_2plus": int((streak >= 2).sum()),
            }
        ]
    )


# --- crypto transforms ---------------------------------------------------------------------


def perp_symbol(symbol: str) -> str:
    """Spot ``BTC/USDT`` -> USDⓈ-M perpetual ``BTC/USDT:USDT``."""

    return symbol if ":" in symbol else f"{symbol}:{symbol.split('/')[1]}"


def parse_funding(rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=["time", "date", "funding_rate"])
    out = pd.DataFrame(
        {
            "time": pd.to_datetime([r["timestamp"] for r in rows], unit="ms"),
            "funding_rate": [float(r["fundingRate"]) for r in rows],
        }
    )
    out["date"] = out["time"].dt.normalize()
    return out[["time", "date", "funding_rate"]]


def funding_daily(raw: pd.DataFrame) -> pd.DataFrame:
    """8-hourly funding -> one row per UTC day: summed rate (cost of holding a day) and mean."""

    if raw.empty:
        return pd.DataFrame(columns=["funding_sum", "funding_mean", "n"])
    grouped = raw.groupby(pd.to_datetime(raw["date"]))["funding_rate"]
    out = pd.DataFrame(
        {"funding_sum": grouped.sum(), "funding_mean": grouped.mean(), "n": grouped.size()}
    )
    out.index.name = "date"
    return out


def parse_open_interest(rows: list[dict], *, today: date) -> pd.DataFrame:
    """Keep completed UTC days only (the current day's snapshot is still moving)."""

    if not rows:
        return pd.DataFrame(columns=["date", "open_interest", "open_interest_value"])
    out = pd.DataFrame(
        {
            "date": pd.to_datetime([r["timestamp"] for r in rows], unit="ms").normalize(),
            "open_interest": [float(r["openInterestAmount"] or "nan") for r in rows],
            "open_interest_value": [float(r["openInterestValue"] or "nan") for r in rows],
        }
    )
    return (
        out[out["date"] < pd.Timestamp(today)]
        .drop_duplicates("date", keep="last")
        .reset_index(drop=True)
    )


def parse_fear_greed(payload: dict) -> pd.DataFrame:
    rows = payload.get("data") or []
    if not rows:
        return pd.DataFrame(columns=["date", "value", "classification"])
    out = pd.DataFrame(
        {
            "date": pd.to_datetime([int(r["timestamp"]) for r in rows], unit="s").normalize(),
            "value": [int(r["value"]) for r in rows],
            "classification": [r["value_classification"] for r in rows],
        }
    )
    return out.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)


# --- loaders for research ------------------------------------------------------------------


def load_funding_daily(symbol: str, data_dir: str | Path = DEFAULT_DATA_DIR) -> pd.DataFrame:
    return funding_daily(read_extra("crypto_funding", symbol, data_dir))


# Shanghai / Shenzhen A-share boards: main boards (60, 00), ChiNext (30), STAR (68).
A_SHARE_PREFIXES = ("60", "00", "30", "68")


def load_fundamentals(
    data_dir: str | Path = DEFAULT_DATA_DIR, *, a_share_only: bool = True
) -> pd.DataFrame:
    """All stored report periods stacked (one row per stock per period).

    The source also lists B shares, Beijing Stock Exchange and NEEQ (新三板) companies; the
    NEEQ ones only report half-yearly and yearly, which roughly doubles those periods.
    ``a_share_only`` keeps the Shanghai and Shenzhen A-share boards.
    """

    root = Path(data_dir) / "extra" / "a_share_fundamentals"
    frames = [pd.read_parquet(p) for p in sorted(root.glob("*.parquet"))]
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    if a_share_only:
        out = out[out["code"].str[:2].isin(A_SHARE_PREFIXES)].reset_index(drop=True)
    return out


# --- update orchestration ------------------------------------------------------------------


@dataclass(frozen=True)
class ExtraResult:
    dataset: str
    key: str
    rows: int
    added: int
    last: str
    error: str = ""


def _result(dataset: str, key: str, merged: pd.DataFrame, added: int) -> ExtraResult:
    last = f"{pd.to_datetime(merged['date']).max():%Y-%m-%d}" if len(merged) else "-"
    return ExtraResult(dataset, key, len(merged), added, last)


def _guard(dataset: str, key: str, fn: Callable[[], ExtraResult]) -> ExtraResult:
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 - one failing source must not stop the rest
        logger.warning("%s %s failed: %s", dataset, key, exc)
        return ExtraResult(dataset, key, 0, 0, "-", f"{type(exc).__name__}: {exc}"[:200])


def stock_pool(universe, symbols: list[str] | None = None) -> list[str]:
    """Stocks for the per-stock datasets: ``--symbols``, else the configured list or index."""

    if symbols:
        return [s.upper() for s in symbols]
    cfg = universe.extra
    if cfg.stocks:
        return list(cfg.stocks)
    if not cfg.stock_index:
        return []
    import akshare as ak

    cons = ak.index_stock_cons_csindex(symbol=cfg.stock_index)
    market = cons["交易所"].map(lambda x: "SH" if "上海" in str(x) else "SZ")
    return sorted(f"{str(c).zfill(6)}.{m}" for c, m in zip(cons["成分券代码"], market))


def _periods_since(start_year: int, today: date) -> list[tuple[int, int]]:
    out = []
    for year in range(start_year, today.year + 1):
        for quarter in range(1, 5):
            period_end = pd.Timestamp(report_period(year, quarter))
            if period_end.date() < today:
                out.append((year, quarter))
    return out


def update_extra(
    universe,
    datasets: Iterable[str] | None = None,
    *,
    symbols: list[str] | None = None,
    data_dir: str | Path = DEFAULT_DATA_DIR,
    today: date | None = None,
    pause: float = 1.0,
    limit_backfill_days: int = 30,
) -> list[ExtraResult]:
    """Download or refresh the selected datasets (default: all). Errors are reported per item."""

    wanted = list(datasets or DATASETS)
    unknown = set(wanted) - set(DATASETS)
    if unknown:
        raise ValueError(f"unknown datasets: {sorted(unknown)}; choose from {list(DATASETS)}")
    today = today or date.today()
    results: list[ExtraResult] = []

    if any(d in wanted for d in A_SHARE_DATASETS):
        import akshare as ak

        cfg = universe.extra
        if {"a_share_turnover", "a_share_valuation"} & set(wanted):
            stocks = stock_pool(universe, symbols)
            logger.info("per-stock datasets for %d stocks", len(stocks))
            for i, symbol in enumerate(stocks):
                if i:
                    time.sleep(pause)
                if "a_share_turnover" in wanted:
                    results.append(
                        _guard(
                            "a_share_turnover",
                            symbol,
                            lambda s=symbol: _update_turnover(ak, s, cfg.stock_start, data_dir),
                        )
                    )
                if "a_share_valuation" in wanted:
                    results.append(
                        _guard(
                            "a_share_valuation",
                            symbol,
                            lambda s=symbol: _update_valuation(ak, s, data_dir),
                        )
                    )
        if "a_share_fundamentals" in wanted:
            for year, quarter in _periods_since(cfg.fundamentals_start_year, today):
                key = f"{year}Q{quarter}"
                recent = date(year, 1, 1) >= today.replace(year=today.year - 1, month=1, day=1)
                if not recent and not read_extra("a_share_fundamentals", key, data_dir).empty:
                    continue  # old periods rarely change; refresh only the last two years
                results.append(
                    _guard(
                        "a_share_fundamentals",
                        key,
                        lambda y=year, q=quarter, k=key: _update_fundamentals(
                            ak, y, q, k, data_dir
                        ),
                    )
                )
                time.sleep(pause)
        if "a_share_margin" in wanted:
            results.append(
                _guard(
                    "a_share_margin",
                    MARKET_KEY,
                    lambda: _result(
                        "a_share_margin",
                        MARKET_KEY,
                        *upsert_extra(
                            "a_share_margin",
                            MARKET_KEY,
                            parse_margin(ak.stock_margin_account_info()),
                            data_dir,
                        ),
                    ),
                )
            )
        if "a_share_limit" in wanted:
            results.append(
                _guard(
                    "a_share_limit",
                    MARKET_KEY,
                    lambda: _update_limit(ak, today, limit_backfill_days, data_dir, pause),
                )
            )

    if any(d in wanted for d in CRYPTO_DATASETS):
        derivatives = universe.extra.crypto_derivatives or [
            i.symbol for i in universe.instruments if i.kind == "crypto"
        ]
        if {"crypto_funding", "crypto_open_interest"} & set(wanted):
            from .crypto import make_exchange

            futures = make_exchange(universe.extra.futures_exchange)
            futures.load_markets()
            for symbol in derivatives:
                if "crypto_funding" in wanted:
                    results.append(
                        _guard(
                            "crypto_funding",
                            symbol,
                            lambda s=symbol: _update_funding(
                                futures, s, universe.start_date, data_dir
                            ),
                        )
                    )
                if "crypto_open_interest" in wanted:
                    results.append(
                        _guard(
                            "crypto_open_interest",
                            symbol,
                            lambda s=symbol: _update_open_interest(futures, s, today, data_dir),
                        )
                    )
        if "crypto_fear_greed" in wanted:
            results.append(
                _guard("crypto_fear_greed", MARKET_KEY, lambda: _update_fear_greed(data_dir))
            )
    return results


def _update_turnover(ak: Any, symbol: str, start: str, data_dir) -> ExtraResult:
    existing = read_extra("a_share_turnover", symbol, data_dir)
    since = start
    if not existing.empty:
        since = (pd.to_datetime(existing["date"]).max() - timedelta(days=14)).strftime("%Y-%m-%d")
    raw = ak.stock_zh_a_hist_sina(
        symbol=sina_code(symbol), start_date=since.replace("-", ""), end_date="21000101", adjust=""
    )
    return _result(
        "a_share_turnover",
        symbol,
        *upsert_extra("a_share_turnover", symbol, parse_turnover(raw), data_dir),
    )


def _update_valuation(ak: Any, symbol: str, data_dir) -> ExtraResult:
    fresh = parse_valuation(ak.stock_value_em(symbol=ak_code(symbol)))
    return _result(
        "a_share_valuation", symbol, *upsert_extra("a_share_valuation", symbol, fresh, data_dir)
    )


def _update_fundamentals(ak: Any, year: int, quarter: int, key: str, data_dir) -> ExtraResult:
    period = report_period(year, quarter)
    fresh = parse_fundamentals(ak.stock_yjbb_em(date=period), period)
    return _result(
        "a_share_fundamentals", key, *upsert_extra("a_share_fundamentals", key, fresh, data_dir)
    )


def _update_limit(ak: Any, today: date, backfill_days: int, data_dir, pause: float) -> ExtraResult:
    existing = read_extra("a_share_limit", MARKET_KEY, data_dir)
    start = today - timedelta(days=backfill_days)
    if not existing.empty:
        start = max(start, pd.to_datetime(existing["date"]).max().date() + timedelta(days=1))
    rows = []
    day = start
    # Completed days only: before the close the source serves the previous day's pool
    # under today's date.
    while day < today:
        if day.weekday() < 5:
            stamp = day.strftime("%Y%m%d")
            frames = []
            for fn in (ak.stock_zt_pool_em, ak.stock_zt_pool_zbgc_em, ak.stock_zt_pool_dtgc_em):
                try:
                    frames.append(fn(date=stamp))
                except Exception as exc:  # noqa: BLE001 - holidays and old days raise or come back empty
                    logger.debug("%s %s: %s", fn.__name__, stamp, exc)
                    frames.append(pd.DataFrame())
            row = limit_stats(day, *frames)
            if not row.empty:
                rows.append(row)
            time.sleep(pause)
        day += timedelta(days=1)
    fresh = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    return _result(
        "a_share_limit", MARKET_KEY, *upsert_extra("a_share_limit", MARKET_KEY, fresh, data_dir)
    )


def _update_funding(futures: Any, symbol: str, start_date: str, data_dir) -> ExtraResult:
    perp = perp_symbol(symbol)
    if perp not in futures.markets:
        raise KeyError(f"{perp} is not listed on {futures.id}")
    existing = read_extra("crypto_funding", symbol, data_dir)
    since = futures.parse8601(f"{start_date}T00:00:00Z")
    if not existing.empty:
        since = int(pd.to_datetime(existing["time"]).max().timestamp() * 1000) + 1
    now_ms = int(datetime.now(UTC).timestamp() * 1000)
    rows: list[dict] = []
    while since < now_ms:
        batch = futures.fetch_funding_rate_history(perp, since=since, limit=1000)
        if not batch:
            break
        rows.extend(batch)
        next_since = batch[-1]["timestamp"] + 1
        if next_since <= since or len(batch) < 1000:
            break
        since = next_since
    return _result(
        "crypto_funding",
        symbol,
        *upsert_extra("crypto_funding", symbol, parse_funding(rows), data_dir),
    )


def _update_open_interest(futures: Any, symbol: str, today: date, data_dir) -> ExtraResult:
    rows = futures.fetch_open_interest_history(perp_symbol(symbol), "1d", limit=30)
    fresh = parse_open_interest(rows, today=today)
    return _result(
        "crypto_open_interest",
        symbol,
        *upsert_extra("crypto_open_interest", symbol, fresh, data_dir),
    )


FEAR_GREED_URL = "https://api.alternative.me/fng/?limit=0&format=json"


def _update_fear_greed(data_dir) -> ExtraResult:
    import requests

    resp = requests.get(FEAR_GREED_URL, timeout=30)
    resp.raise_for_status()
    fresh = parse_fear_greed(resp.json())
    return _result(
        "crypto_fear_greed",
        MARKET_KEY,
        *upsert_extra("crypto_fear_greed", MARKET_KEY, fresh, data_dir),
    )
