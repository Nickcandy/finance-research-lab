import numpy as np
import pandas as pd
import pytest

pytest.importorskip("vectorbt")

from finance_research_lab.quant.backtest import (
    Costs,
    executed_position,
    reference_equity,
    run_backtest,
)
from finance_research_lab.quant.metrics import compute_metrics, drawdown
from finance_research_lab.quant.strategies import STRATEGIES, donchian, ma_filter


def _bars(n=600, seed=7):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2015-01-01", periods=n)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.015, n)))
    open_ = close * np.exp(rng.normal(0, 0.004, n))
    return pd.DataFrame({"open": open_, "close": close}, index=idx)


def test_ma_filter_is_false_during_warmup_and_tracks_crossings():
    idx = pd.bdate_range("2020-01-01", periods=6)
    close = pd.Series([10, 10, 10, 12, 8, 13.0], index=idx)
    target = ma_filter(close, window=3)
    assert target.tolist() == [False, False, False, True, False, True]


def test_donchian_enters_on_new_high_and_exits_on_new_low():
    idx = pd.bdate_range("2020-01-01", periods=8)
    close = pd.Series([10, 11, 10, 12, 11.5, 11, 9, 9.5], index=idx)
    target = donchian(close, entry=3, exit=2)
    # day 3: 12 > max(10, 11, 10) -> enter; day 5: 11 < min(12, 11.5) -> exit
    assert target.tolist() == [False, False, False, True, True, False, False, False]


def test_param_grid_skips_invalid_donchian_combinations():
    combos = STRATEGIES["donchian"].param_grid()
    assert combos and all(c["exit"] < c["entry"] for c in combos)


def test_signal_trades_at_next_open_not_same_close():
    target = pd.Series([False, True, True, False, False], index=pd.bdate_range("2020-01-01", periods=5))
    assert executed_position(target).tolist() == [False, False, True, True, False]


def test_vectorbt_matches_reference_loop_with_costs():
    bars = _bars()
    target = ma_filter(bars["close"], 50)
    costs = Costs(fee=0.001, slippage=0.0007)
    result = run_backtest(bars, target, costs=costs, periods_per_year=252)
    ref = reference_equity(bars, target, costs=costs)
    assert np.allclose(result.equity.to_numpy(), ref.to_numpy(), rtol=1e-10)
    assert len(result.trades) > 3


def test_first_fill_uses_next_open_with_slippage():
    bars = _bars()
    target = ma_filter(bars["close"], 50)
    costs = Costs(fee=0.0, slippage=0.001)
    result = run_backtest(bars, target, costs=costs, periods_per_year=252)
    first = result.trades.iloc[0]
    signal_day = target[target].index[0]
    fill_day = bars.index[bars.index.get_loc(signal_day) + 1]
    assert first["entry_date"] == fill_day
    assert first["entry_price"] == pytest.approx(bars.loc[fill_day, "open"] * 1.001)


def test_window_backtest_uses_signals_from_full_history():
    bars = _bars()
    target = ma_filter(bars["close"], 50)
    start = bars.index[300].strftime("%Y-%m-%d")
    result = run_backtest(bars, target, costs=Costs(), periods_per_year=252, start=start)
    assert result.equity.index[0] == bars.index[300]
    # the window is already warmed up: position on day one follows the previous day's target
    assert bool(result.position.iloc[0]) == bool(target.iloc[299])
    ref = reference_equity(bars, target, costs=Costs(), start=start)
    assert np.allclose(result.equity.to_numpy(), ref.to_numpy(), rtol=1e-10)


def test_metrics_on_known_curve():
    idx = pd.to_datetime(["2020-01-01", "2020-07-01", "2021-01-01"])
    equity = pd.Series([100.0, 50.0, 200.0], index=idx)
    m = compute_metrics(equity, periods_per_year=2, trades=2)
    assert m.total_return == pytest.approx(1.0)
    assert m.cagr == pytest.approx(1.0, rel=1e-2)
    assert m.max_drawdown == pytest.approx(-0.5)
    assert m.calmar == pytest.approx(m.cagr / 0.5)
    assert drawdown(equity).tolist() == [0.0, -0.5, 0.0]
