"""Long-only, all-in/all-out backtests on daily bars.

The execution rules are fixed here so strategies cannot break them:

* a strategy's target is decided at the close of day *t*;
* the trade happens at the **open of day t+1** (no look-ahead);
* every fill pays ``fee`` on traded value and ``slippage`` on price.

vectorbt does the simulation; :func:`reference_equity` is a plain-Python re-implementation
of the same rules used to cross-check it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .metrics import Metrics, compute_metrics

DEFAULT_INIT_CASH = 100_000.0


@dataclass(frozen=True)
class Costs:
    fee: float = 0.00015
    slippage: float = 0.0005


@dataclass
class BacktestResult:
    equity: pd.Series
    position: pd.Series
    trades: pd.DataFrame
    metrics: Metrics
    benchmark_equity: pd.Series
    benchmark_metrics: Metrics
    params: dict = field(default_factory=dict)


def executed_position(target: pd.Series) -> pd.Series:
    """Position actually held during each bar: yesterday's target, filled at today's open."""

    return target.astype(bool).shift(1, fill_value=False).rename("position")


def _window(frame: pd.DataFrame | pd.Series, start: str | None, end: str | None):
    return frame.loc[start:end] if (start or end) else frame


def run_backtest(
    bars: pd.DataFrame,
    target: pd.Series,
    *,
    costs: Costs,
    periods_per_year: int,
    start: str | None = None,
    end: str | None = None,
    init_cash: float = DEFAULT_INIT_CASH,
    params: dict | None = None,
) -> BacktestResult:
    """Backtest ``target`` (computed on the full history) over ``[start, end]``.

    ``bars`` needs ``open`` and ``close`` columns of adjusted prices indexed by date.
    """

    import vectorbt as vbt

    position_full = executed_position(target.reindex(bars.index).fillna(False))
    window = _window(bars, start, end)
    if len(window) < 2:
        raise ValueError("backtest window has fewer than two bars")
    position = position_full.loc[window.index]
    prev = position.shift(1, fill_value=False)
    entries = position & ~prev
    exits = ~position & prev

    pf = vbt.Portfolio.from_signals(
        window["close"],
        entries,
        exits,
        price=window["open"],
        fees=costs.fee,
        slippage=costs.slippage,
        init_cash=init_cash,
        freq="1D",
    )
    equity = pf.value().rename("equity")
    trades = _trades_frame(pf)
    metrics = compute_metrics(
        equity, periods_per_year=periods_per_year, position=position, trades=len(trades)
    )
    benchmark = buy_and_hold(window, costs=costs, init_cash=init_cash)
    benchmark_metrics = compute_metrics(benchmark, periods_per_year=periods_per_year, trades=1)
    return BacktestResult(
        equity=equity,
        position=position,
        trades=trades,
        metrics=metrics,
        benchmark_equity=benchmark,
        benchmark_metrics=benchmark_metrics,
        params=dict(params or {}),
    )


def buy_and_hold(window: pd.DataFrame, *, costs: Costs, init_cash: float = DEFAULT_INIT_CASH) -> pd.Series:
    """Buy at the first open of the window (same costs) and hold."""

    entry = window["open"].iloc[0] * (1 + costs.slippage)
    shares = init_cash / (entry * (1 + costs.fee))
    return (window["close"] * shares).rename("benchmark")


def _trades_frame(pf) -> pd.DataFrame:
    records = pf.trades.records_readable
    columns = {
        "Entry Timestamp": "entry_date",
        "Avg Entry Price": "entry_price",
        "Exit Timestamp": "exit_date",
        "Avg Exit Price": "exit_price",
        "PnL": "pnl",
        "Return": "return",
        "Status": "status",
    }
    if records.empty:
        return pd.DataFrame(columns=list(columns.values()))
    frame = records[list(columns)].rename(columns=columns)
    frame.loc[frame["status"] == "Open", "exit_date"] = pd.NaT
    frame.loc[frame["status"] == "Open", "exit_price"] = np.nan
    return frame.reset_index(drop=True)


def reference_equity(
    bars: pd.DataFrame,
    target: pd.Series,
    *,
    costs: Costs,
    start: str | None = None,
    end: str | None = None,
    init_cash: float = DEFAULT_INIT_CASH,
) -> pd.Series:
    """Same rules as :func:`run_backtest`, written as an explicit loop for verification."""

    position = executed_position(target.reindex(bars.index).fillna(False))
    window = _window(bars, start, end)
    position = position.loc[window.index]
    cash, shares, held = init_cash, 0.0, False
    values = []
    for date, row in window.iterrows():
        want = bool(position.loc[date])
        if want and not held:
            price = row["open"] * (1 + costs.slippage)
            shares = cash / (price * (1 + costs.fee))
            cash, held = 0.0, True
        elif held and not want:
            price = row["open"] * (1 - costs.slippage)
            cash = shares * price * (1 - costs.fee)
            shares, held = 0.0, False
        values.append(cash + shares * row["close"])
    return pd.Series(values, index=window.index, name="equity")
