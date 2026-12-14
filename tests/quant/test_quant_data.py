from datetime import date

import pandas as pd
import pytest

from finance_research_lab.quant.data import BAR_COLUMNS
from finance_research_lab.quant.data.a_share import baostock_code
from finance_research_lab.quant.data.store import (
    adjust,
    check_bars,
    merge_incremental,
    read_raw_bars,
    reconcile,
    write_raw_bars,
)
from finance_research_lab.quant.universe import load_universe


def _frame(dates, closes, factors=None):
    n = len(dates)
    return pd.DataFrame(
        {
            "date": pd.to_datetime(dates),
            "open": closes,
            "high": [c * 1.01 for c in closes],
            "low": [c * 0.99 for c in closes],
            "close": closes,
            "volume": [1.0] * n,
            "amount": [1.0] * n,
            "adj_factor": factors or [1.0] * n,
        }
    )[BAR_COLUMNS]


def test_baostock_code():
    assert baostock_code("000300.SH") == "sh.000300"
    assert baostock_code("159915.sz") == "sz.159915"
    with pytest.raises(ValueError):
        baostock_code("BTC/USDT")


def test_parquet_roundtrip_and_adjust(tmp_path):
    frame = _frame(["2024-01-02", "2024-01-03"], [10.0, 9.0], [1.0, 1.1])
    write_raw_bars("510300.SH", frame, tmp_path)
    loaded = read_raw_bars("510300.SH", tmp_path)
    adjusted = adjust(loaded)
    assert adjusted["close"].tolist() == pytest.approx([10.0, 9.9])
    assert adjusted["raw_close"].tolist() == [10.0, 9.0]


def test_merge_incremental_appends_and_detects_rebased_history():
    old = _frame(["2024-01-02", "2024-01-03", "2024-01-04"], [10.0, 11.0, 12.0])
    new = _frame(["2024-01-04", "2024-01-05"], [12.0, 13.0])
    merged, ok = merge_incremental(old, new)
    assert ok and merged["close"].tolist() == [10.0, 11.0, 12.0, 13.0]

    rebased = _frame(["2024-01-04", "2024-01-05"], [12.0, 13.0], [1.05, 1.05])
    _, ok = merge_incremental(old, rebased)
    assert not ok


def test_reconcile_repairs_missing_split_and_keeps_real_dividend():
    dates = pd.bdate_range("2024-01-01", periods=5)
    index = _frame(dates, [100.0, 101.0, 102.0, 103.0, 104.0])
    # day 2: provider booked a correct 2% dividend; day 3: 1:3 consolidation, factor missing
    etf_close = [1.0, 1.01 * 0.98, 1.02 * 0.98 * 3, 1.03 * 0.98 * 3, 1.04 * 0.98 * 3]
    factors = [1.0, 1.0 / 0.98, 1.0 / 0.98, 1.0 / 0.98, 1.0 / 0.98]
    etf = _frame(dates, etf_close, factors)
    fixed, repairs = reconcile(etf, index)
    assert [r.date for r in repairs] == [dates[2].strftime("%Y-%m-%d")]
    adj = fixed["close"] * fixed["adj_factor"]
    assert (adj / adj.iloc[0]).tolist() == pytest.approx([1.0, 1.01, 1.02, 1.03, 1.04])


def test_check_bars_flags_problems():
    frame = _frame(["2024-01-02", "2024-01-02", "2024-03-01"], [10.0, 10.0, 15.0])
    messages = [i.message for i in check_bars(frame, "etf", today=date(2024, 3, 2))]
    assert any("duplicate" in m for m in messages)
    assert any("gap" in m for m in messages)
    assert any("move" in m for m in messages)
    clean = _frame(["2024-01-02", "2024-01-03"], [10.0, 10.1])
    assert check_bars(clean, "etf", today=date(2024, 1, 4)) == []


def test_load_universe(tmp_path):
    path = tmp_path / "u.yaml"
    path.write_text(
        """
split_date: "2020-01-01"
costs: {etf: {fee: 0.001, slippage: 0.002}}
paper: {strategy: donchian, params: {entry: 60, exit: 20}, init_cash: 5000}
instruments:
  - {symbol: 510300.sh, name: 沪深300ETF, kind: etf, paper: true, tracks: 000300.sh}
  - {symbol: BTC/USDT, name: BTC, kind: crypto}
""",
        encoding="utf-8",
    )
    u = load_universe(path)
    etf = u.get("510300.SH")
    assert etf.tracks == "000300.SH" and etf.paper and etf.periods_per_year == 252
    assert u.get("BTC/USDT").periods_per_year == 365
    assert u.costs_for(etf).fee == 0.001
    assert u.paper.strategy == "donchian" and u.paper.params == {"entry": 60, "exit": 20}
    assert [i.symbol for i in u.paper_instruments] == ["510300.SH"]
    with pytest.raises(KeyError):
        u.get("600519.SH")
