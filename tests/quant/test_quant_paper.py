from datetime import date

import pandas as pd
import pytest

from finance_research_lab.quant.backtest import Costs
from finance_research_lab.quant.paper import load_ledger, nav_history, run_paper
from finance_research_lab.quant.universe import Instrument, PaperConfig, Universe


def _universe():
    return Universe(
        instruments=(Instrument("510300.SH", "ETF", "etf", paper=True),),
        costs={"etf": Costs(fee=0.001, slippage=0.0)},
        paper=PaperConfig(strategy="ma", params={"window": 3}, init_cash=1000.0),
    )


def _bars(closes):
    idx = pd.bdate_range("2024-01-01", periods=len(closes))
    closes = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"open": closes + 0.5, "close": closes})


def test_signal_is_filled_at_next_open_on_the_following_run(tmp_path):
    db = tmp_path / "paper.sqlite3"
    u = _universe()
    bars = _bars([10, 10, 10, 12, 13, 14])  # MA(3) crosses up on day 4 (index 3)

    first = run_paper(u, run_date=date(2024, 1, 4), db_path=db, bars_by_symbol={"510300.SH": bars.iloc[:4]})
    assert first[0].target is True and "pending" in first[0].action and first[0].value == 1000.0

    second = run_paper(u, run_date=date(2024, 1, 8), db_path=db, bars_by_symbol={"510300.SH": bars})
    ledger = load_ledger(db)
    fill = ledger["fills"].iloc[0]
    assert fill["side"] == "buy" and fill["fill_date"] == bars.index[4].strftime("%Y-%m-%d")
    assert fill["price"] == pytest.approx(13.5)  # day-5 open, no slippage
    shares = 1000.0 / (13.5 * 1.001)
    assert second[0].value == pytest.approx(shares * 14.0)
    assert ledger["signals"].set_index("bar_date")["status"].to_dict() == {
        bars.index[3].strftime("%Y-%m-%d"): "filled",
        bars.index[5].strftime("%Y-%m-%d"): "no_trade",
    }
    assert list(nav_history(db)["total"].round(6)) == [1000.0, round(shares * 14.0, 6)]


def test_rerun_on_same_data_is_idempotent(tmp_path):
    db = tmp_path / "paper.sqlite3"
    u = _universe()
    bars = {"510300.SH": _bars([10, 10, 10, 12])}
    run_paper(u, run_date=date(2024, 1, 4), db_path=db, bars_by_symbol=bars)
    run_paper(u, run_date=date(2024, 1, 4), db_path=db, bars_by_symbol=bars)
    ledger = load_ledger(db)
    assert len(ledger["signals"]) == 1 and len(ledger["nav"]) == 1 and ledger["fills"].empty


def test_requires_paper_instruments():
    u = Universe(instruments=(Instrument("510300.SH", "ETF", "etf"),), costs={})
    with pytest.raises(ValueError):
        run_paper(u)
