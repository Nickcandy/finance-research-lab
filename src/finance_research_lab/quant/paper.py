"""Paper trading: weekly signals, simulated fills, and a NAV ledger in SQLite.

Each paper instrument gets its own cash sleeve (``init_cash`` split equally). On every run:

1. A pending signal from an earlier run is filled at the **open of the first bar after the
   signal date**, with the same costs as the backtests.
2. The strategy is evaluated on the latest completed bar and the signal is recorded.
3. Each sleeve is marked to the latest close and a NAV row is written.

Prices are back-adjusted, so "shares" are in adjusted units; values and returns are exact.
Nothing here places real orders.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from .data.store import DEFAULT_DATA_DIR, load_instrument
from .strategies import get_strategy
from .universe import Instrument, Universe

DEFAULT_DB = DEFAULT_DATA_DIR / "paper.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS sleeves (
    symbol TEXT PRIMARY KEY, cash REAL NOT NULL, shares REAL NOT NULL,
    init_cash REAL NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS signals (
    symbol TEXT NOT NULL, bar_date TEXT NOT NULL, target INTEGER NOT NULL, close REAL NOT NULL,
    strategy TEXT NOT NULL, params TEXT NOT NULL, detail TEXT NOT NULL, recorded_at TEXT NOT NULL,
    status TEXT NOT NULL,  -- pending | filled | no_trade | superseded
    PRIMARY KEY (symbol, bar_date)
);
CREATE TABLE IF NOT EXISTS fills (
    id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL, signal_date TEXT NOT NULL,
    fill_date TEXT NOT NULL, side TEXT NOT NULL, price REAL NOT NULL, shares REAL NOT NULL,
    fee REAL NOT NULL, recorded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS nav (
    run_date TEXT NOT NULL, symbol TEXT NOT NULL, bar_date TEXT NOT NULL, close REAL NOT NULL,
    cash REAL NOT NULL, shares REAL NOT NULL, value REAL NOT NULL,
    PRIMARY KEY (run_date, symbol)
);
"""


def connect(db_path: str | Path = DEFAULT_DB) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def signal_detail(strategy: str, close: pd.Series, params: dict) -> dict:
    """Human-readable context for the latest signal (distance to the trigger levels)."""

    last = float(close.iloc[-1])
    if strategy == "ma":
        ma = float(close.rolling(params["window"]).mean().iloc[-1])
        return {"ma": ma, "distance": last / ma - 1.0}
    if strategy == "donchian":
        upper = float(close.rolling(params["entry"]).max().shift(1).iloc[-1])
        lower = float(close.rolling(params["exit"]).min().shift(1).iloc[-1])
        return {"upper": upper, "lower": lower, "to_upper": upper / last - 1.0, "to_lower": lower / last - 1.0}
    return {}


@dataclass(frozen=True)
class PaperLine:
    symbol: str
    name: str
    bar_date: str
    close: float
    target: bool
    holding: bool
    action: str
    value: float
    detail: dict


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def run_paper(
    universe: Universe,
    *,
    run_date: date | None = None,
    data_dir: str | Path = DEFAULT_DATA_DIR,
    db_path: str | Path | None = None,
    bars_by_symbol: dict[str, pd.DataFrame] | None = None,
) -> list[PaperLine]:
    insts = universe.paper_instruments
    if not insts:
        raise ValueError("no instruments with `paper: true` in the universe")
    cfg = universe.paper
    spec = get_strategy(cfg.strategy)
    params = {**spec.defaults, **cfg.params}
    run_day = (run_date or date.today()).isoformat()
    lines = []
    with connect(db_path or Path(data_dir) / "paper.sqlite3") as conn:
        for inst in insts:
            bars = (bars_by_symbol or {}).get(inst.symbol)
            if bars is None:
                bars = load_instrument(inst, data_dir)
            lines.append(
                _run_one(conn, universe, inst, bars, cfg.init_cash / len(insts), spec.name, params, run_day)
            )
    return lines


def _run_one(conn, universe, inst: Instrument, bars, sleeve_cash, strategy, params, run_day) -> PaperLine:
    costs = universe.costs_for(inst)
    row = conn.execute("SELECT * FROM sleeves WHERE symbol=?", (inst.symbol,)).fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO sleeves VALUES (?,?,?,?,?)", (inst.symbol, sleeve_cash, 0.0, sleeve_cash, _now())
        )
        cash, shares = sleeve_cash, 0.0
    else:
        cash, shares = row["cash"], row["shares"]
    action = "no change"

    # 1) fill the pending signal (only the most recent one counts)
    pending = conn.execute(
        "SELECT * FROM signals WHERE symbol=? AND status='pending' ORDER BY bar_date DESC", (inst.symbol,)
    ).fetchall()
    for stale in pending[1:]:
        conn.execute(
            "UPDATE signals SET status='superseded' WHERE symbol=? AND bar_date=?",
            (inst.symbol, stale["bar_date"]),
        )
    if pending:
        sig = pending[0]
        after = bars.loc[bars.index > pd.Timestamp(sig["bar_date"])]
        if not after.empty:
            fill_date, fill_open = after.index[0], float(after["open"].iloc[0])
            want = bool(sig["target"])
            if want and shares == 0:
                price = fill_open * (1 + costs.slippage)
                shares = cash / (price * (1 + costs.fee))
                fee = shares * price * costs.fee
                cash = 0.0
                side = "buy"
            elif not want and shares > 0:
                price = fill_open * (1 - costs.slippage)
                gross = shares * price
                fee = gross * costs.fee
                cash, side, filled_shares = gross - fee, "sell", shares
                shares = 0.0
            else:
                side = None
            if side:
                conn.execute(
                    "INSERT INTO fills (symbol, signal_date, fill_date, side, price, shares, fee, recorded_at)"
                    " VALUES (?,?,?,?,?,?,?,?)",
                    (
                        inst.symbol,
                        sig["bar_date"],
                        fill_date.strftime("%Y-%m-%d"),
                        side,
                        price,
                        shares if side == "buy" else filled_shares,
                        fee,
                        _now(),
                    ),
                )
                action = f"{side} @ {fill_date:%Y-%m-%d} open"
            conn.execute(
                "UPDATE signals SET status=? WHERE symbol=? AND bar_date=?",
                ("filled" if side else "no_trade", inst.symbol, sig["bar_date"]),
            )
            conn.execute(
                "UPDATE sleeves SET cash=?, shares=? WHERE symbol=?", (cash, shares, inst.symbol)
            )

    # 2) record today's signal on the latest completed bar
    spec = get_strategy(strategy)
    target = bool(spec.signal(bars["close"], **params).iloc[-1])
    bar_date = bars.index[-1].strftime("%Y-%m-%d")
    close = float(bars["close"].iloc[-1])
    detail = signal_detail(strategy, bars["close"], params)
    holding = shares > 0
    exists = conn.execute(
        "SELECT 1 FROM signals WHERE symbol=? AND bar_date=?", (inst.symbol, bar_date)
    ).fetchone()
    if not exists:
        status = "pending" if target != holding else "no_trade"
        conn.execute(
            "INSERT INTO signals VALUES (?,?,?,?,?,?,?,?,?)",
            (inst.symbol, bar_date, int(target), close, strategy, json.dumps(params),
             json.dumps(detail), _now(), status),
        )
        if status == "pending":
            action = f"{'buy' if target else 'sell'} at next open (pending)"

    # 3) mark to market
    value = cash + shares * close
    conn.execute(
        "INSERT OR REPLACE INTO nav VALUES (?,?,?,?,?,?,?)",
        (run_day, inst.symbol, bar_date, close, cash, shares, value),
    )
    return PaperLine(inst.symbol, inst.name, bar_date, close, target, holding, action, value, detail)


def load_ledger(db_path: str | Path = DEFAULT_DB) -> dict[str, pd.DataFrame]:
    """All paper-trading tables as DataFrames (empty frames if nothing has run yet)."""

    if not Path(db_path).exists():
        return {name: pd.DataFrame() for name in ("sleeves", "signals", "fills", "nav")}
    with connect(db_path) as conn:
        return {
            name: pd.read_sql_query(f"SELECT * FROM {name}", conn)
            for name in ("sleeves", "signals", "fills", "nav")
        }


def nav_history(db_path: str | Path = DEFAULT_DB) -> pd.DataFrame:
    """Total and per-symbol NAV by run date."""

    nav = load_ledger(db_path)["nav"]
    if nav.empty:
        return nav
    wide = nav.pivot(index="run_date", columns="symbol", values="value").sort_index()
    wide["total"] = wide.sum(axis=1)
    return wide
