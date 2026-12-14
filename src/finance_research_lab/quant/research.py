"""Research workflows on top of the backtester: single runs, in/out-of-sample, sweeps."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .backtest import BacktestResult, reference_equity, run_backtest
from .data.store import DEFAULT_DATA_DIR, load_instrument
from .strategies import get_strategy
from .universe import Instrument, Universe


@dataclass
class InstrumentStudy:
    inst: Instrument
    strategy: str
    params: dict
    full: BacktestResult
    in_sample: BacktestResult | None
    out_of_sample: BacktestResult | None
    sweep: pd.DataFrame
    reference_gap: float  # max relative difference vectorbt vs reference loop


def backtest_instrument(
    universe: Universe,
    inst: Instrument,
    strategy: str,
    params: dict | None = None,
    *,
    start: str | None = None,
    end: str | None = None,
    bars: pd.DataFrame | None = None,
    data_dir: str | Path = DEFAULT_DATA_DIR,
) -> BacktestResult:
    spec = get_strategy(strategy)
    merged = {**spec.defaults, **(params or {})}
    bars = load_instrument(inst, data_dir) if bars is None else bars
    target = spec.signal(bars["close"], **merged)
    return run_backtest(
        bars,
        target,
        costs=universe.costs_for(inst),
        periods_per_year=inst.periods_per_year,
        start=start,
        end=end,
        params=merged,
    )


def _split(bars: pd.DataFrame, split_date: str) -> tuple[str | None, str | None]:
    """Return (in-sample end, out-of-sample start) or None when a side has < 1 year of data."""

    split = pd.Timestamp(split_date)
    before = bars.loc[: split - pd.Timedelta(days=1)]
    after = bars.loc[split:]
    is_end = before.index[-1].strftime("%Y-%m-%d") if len(before) > 250 else None
    oos_start = after.index[0].strftime("%Y-%m-%d") if len(after) > 250 else None
    return is_end, oos_start


def sweep(
    universe: Universe,
    inst: Instrument,
    strategy: str,
    *,
    bars: pd.DataFrame | None = None,
    data_dir: str | Path = DEFAULT_DATA_DIR,
) -> pd.DataFrame:
    """Run every parameter combination on the in-sample and out-of-sample windows.

    Signals are always computed on the full history, so the out-of-sample window starts with
    warmed-up indicators; only the evaluation window changes.
    """

    spec = get_strategy(strategy)
    bars = load_instrument(inst, data_dir) if bars is None else bars
    is_end, oos_start = _split(bars, universe.split_date)
    rows = []
    for params in spec.param_grid():
        row: dict = dict(params)
        windows = {"full": (None, None)}
        if is_end:
            windows["is"] = (None, is_end)
        if oos_start:
            windows["oos"] = (oos_start, None)
        for name, (start, end) in windows.items():
            result = backtest_instrument(universe, inst, strategy, params, start=start, end=end, bars=bars)
            m, b = result.metrics, result.benchmark_metrics
            row[f"{name}_cagr"] = m.cagr
            row[f"{name}_sharpe"] = m.sharpe
            row[f"{name}_mdd"] = m.max_drawdown
            row[f"{name}_bench_cagr"] = b.cagr
            row[f"{name}_bench_sharpe"] = b.sharpe
            row[f"{name}_bench_mdd"] = b.max_drawdown
        rows.append(row)
    return pd.DataFrame(rows)


def study_instrument(
    universe: Universe,
    inst: Instrument,
    strategy: str,
    params: dict | None = None,
    *,
    data_dir: str | Path = DEFAULT_DATA_DIR,
) -> InstrumentStudy:
    spec = get_strategy(strategy)
    merged = {**spec.defaults, **(params or {})}
    bars = load_instrument(inst, data_dir)
    is_end, oos_start = _split(bars, universe.split_date)
    full = backtest_instrument(universe, inst, strategy, merged, bars=bars)
    in_sample = (
        backtest_instrument(universe, inst, strategy, merged, end=is_end, bars=bars) if is_end else None
    )
    out_of_sample = (
        backtest_instrument(universe, inst, strategy, merged, start=oos_start, bars=bars)
        if oos_start
        else None
    )
    target = spec.signal(bars["close"], **merged)
    ref = reference_equity(bars, target, costs=universe.costs_for(inst))
    gap = float(((full.equity - ref).abs() / ref).max())
    return InstrumentStudy(
        inst=inst,
        strategy=strategy,
        params=merged,
        full=full,
        in_sample=in_sample,
        out_of_sample=out_of_sample,
        sweep=sweep(universe, inst, strategy, bars=bars),
        reference_gap=gap,
    )
