"""JSON payloads for the quant pages of the web app (read-only).

Nothing here downloads data or runs the paper account: the pages show what
``finance-lab quant data update`` / ``quant paper run`` left on disk.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import Any

import pandas as pd

from .data.store import DEFAULT_DATA_DIR, bars_path, load_instrument
from .metrics import drawdown
from .paper import load_ledger, signal_detail
from .research import _split, backtest_instrument, sweep
from .strategies import STRATEGIES, get_strategy
from .universe import DEFAULT_UNIVERSE_PATH, Instrument, Universe, load_universe

CHART_FREQ = "W-FRI"  # equity curves are sent weekly: last value, worst drawdown of the week


class QuantRequestError(ValueError):
    """Bad symbol/strategy/params from the client (HTTP 400)."""


class QuantDataMissing(LookupError):
    """No local bars for the instrument yet (HTTP 404)."""


def _num(value: Any) -> float | None:
    if value is None:
        return None
    value = float(value)
    return None if math.isnan(value) or math.isinf(value) else value


def _metrics(m) -> dict[str, Any]:
    return {k: (v if isinstance(v, str) else _num(v)) for k, v in m.as_dict().items()}


@dataclass
class QuantService:
    universe_path: str | Path = DEFAULT_UNIVERSE_PATH
    data_dir: str | Path = DEFAULT_DATA_DIR
    db_path: str | Path | None = None
    universe: Universe | None = None
    _bars: dict[str, tuple[tuple, pd.DataFrame]] = field(default_factory=dict, repr=False)
    _sweeps: dict[tuple, list[dict]] = field(default_factory=dict, repr=False)
    _lock: Lock = field(default_factory=Lock, repr=False)

    def __post_init__(self) -> None:
        if self.db_path is None:
            self.db_path = Path(self.data_dir) / "paper.sqlite3"

    # ---- inputs -----------------------------------------------------------

    def _universe(self) -> Universe:
        if self.universe is None:
            self.universe = load_universe(self.universe_path)
        return self.universe

    def _instrument(self, symbol: str) -> Instrument:
        try:
            return self._universe().get(symbol)
        except KeyError as exc:
            raise QuantRequestError(f"不在标的池里：{symbol}") from exc

    def _stamp(self, inst: Instrument) -> tuple:
        paths = [bars_path(inst.symbol, self.data_dir)]
        if inst.tracks:
            paths.append(bars_path(inst.tracks, self.data_dir))
        return tuple(p.stat().st_mtime_ns if p.exists() else 0 for p in paths)

    def bars(self, inst: Instrument) -> pd.DataFrame:
        stamp = self._stamp(inst)
        if stamp[0] == 0:
            raise QuantDataMissing(f"{inst.label} 还没有本地数据，先运行 finance-lab quant data update")
        with self._lock:
            cached = self._bars.get(inst.symbol)
            if cached and cached[0] == stamp:
                return cached[1]
        frame = load_instrument(inst, self.data_dir)
        with self._lock:
            self._bars[inst.symbol] = (stamp, frame)
        return frame

    @staticmethod
    def _params(strategy: str, raw: dict[str, str] | None) -> dict[str, int]:
        spec = get_strategy(strategy)
        params = dict(spec.defaults)
        for key, value in (raw or {}).items():
            if key not in spec.defaults:
                raise QuantRequestError(f"未知参数：{key}")
            try:
                number = int(value)
            except (TypeError, ValueError) as exc:
                raise QuantRequestError(f"参数 {key} 必须是整数") from exc
            if not 2 <= number <= 1000:
                raise QuantRequestError(f"参数 {key} 超出范围（2–1000）")
            params[key] = number
        if strategy == "donchian" and params["exit"] >= params["entry"]:
            raise QuantRequestError("离场天数要小于入场天数")
        return params

    @staticmethod
    def _strategy(name: str) -> str:
        if name not in STRATEGIES:
            raise QuantRequestError(f"未知策略：{name}")
        return name

    # ---- payloads ---------------------------------------------------------

    def overview(self) -> dict[str, Any]:
        u = self._universe()
        spec = get_strategy(u.paper.strategy)
        params = {**spec.defaults, **u.paper.params}
        rows = []
        for inst in u.instruments:
            row: dict[str, Any] = {
                "symbol": inst.symbol,
                "name": inst.name,
                "kind": inst.kind,
                "paper": inst.paper,
                "available": False,
            }
            try:
                b = self.bars(inst)
            except QuantDataMissing:
                rows.append(row)
                continue
            target = spec.signal(b["close"], **params)
            changes = target[target != target.shift()].index
            detail = signal_detail(spec.name, b["close"], params)
            row.update(
                available=True,
                first_date=b.index[0].strftime("%Y-%m-%d"),
                last_date=b.index[-1].strftime("%Y-%m-%d"),
                close=_num(b["close"].iloc[-1]),
                holding=bool(target.iloc[-1]),
                last_change=changes[-1].strftime("%Y-%m-%d") if len(changes) > 1 else None,
                detail={k: _num(v) for k, v in detail.items()},
            )
            rows.append(row)
        return {
            "split_date": u.split_date,
            "signal_strategy": {"name": spec.name, "label": spec.label, "params": params},
            "strategies": [
                {"name": s.name, "label": s.label, "defaults": s.defaults, "grid": s.grid}
                for s in STRATEGIES.values()
            ],
            "instruments": rows,
        }

    def backtest(self, symbol: str, strategy: str, raw_params: dict[str, str] | None = None) -> dict[str, Any]:
        u = self._universe()
        inst = self._instrument(symbol)
        strategy = self._strategy(strategy)
        params = self._params(strategy, raw_params)
        b = self.bars(inst)
        full = backtest_instrument(u, inst, strategy, params, bars=b)
        windows: dict[str, Any] = {"full": full}
        is_end, oos_start = _split(b, u.split_date)
        if is_end:
            windows["is"] = backtest_instrument(u, inst, strategy, params, end=is_end, bars=b)
        if oos_start:
            windows["oos"] = backtest_instrument(u, inst, strategy, params, start=oos_start, bars=b)

        eq, bench = full.equity, full.benchmark_equity
        daily = pd.DataFrame(
            {
                "equity": eq / eq.iloc[0],
                "benchmark": bench / bench.iloc[0],
                "drawdown": drawdown(eq),
                "benchmark_drawdown": drawdown(bench),
                "last_day": eq.index,
            }
        )
        weekly = daily.resample(CHART_FREQ).agg(
            {
                "equity": "last",
                "benchmark": "last",
                "drawdown": "min",
                "benchmark_drawdown": "min",
                "last_day": "last",  # label each week by its last real bar, never a future Friday
            }
        ).dropna()
        series = [
            {
                "date": row["last_day"].strftime("%Y-%m-%d"),
                **{k: _num(v) for k, v in row.items() if k != "last_day"},
            }
            for _, row in weekly.iterrows()
        ]
        trades = json.loads(full.trades.to_json(orient="records", date_format="iso"))
        for trade in trades:
            for key in ("entry_date", "exit_date"):
                if trade.get(key):
                    trade[key] = trade[key][:10]
        return {
            "symbol": inst.symbol,
            "name": inst.name,
            "kind": inst.kind,
            "strategy": strategy,
            "params": params,
            "split_date": u.split_date,
            "costs": vars(u.costs_for(inst)),
            "series": series,
            "metrics": {
                name: {"strategy": _metrics(r.metrics), "benchmark": _metrics(r.benchmark_metrics)}
                for name, r in windows.items()
            },
            "trades": trades,
        }

    def sweep(self, symbol: str, strategy: str) -> dict[str, Any]:
        u = self._universe()
        inst = self._instrument(symbol)
        strategy = self._strategy(strategy)
        b = self.bars(inst)
        key = (inst.symbol, strategy, self._stamp(inst))
        with self._lock:
            rows = self._sweeps.get(key)
        if rows is None:
            table = sweep(u, inst, strategy, bars=b)
            spec = get_strategy(strategy)
            rows = [
                {k: (int(v) if k in spec.defaults else _num(v)) for k, v in row.items()}
                for row in table.to_dict(orient="records")
            ]
            with self._lock:
                self._sweeps[key] = rows
        spec = get_strategy(strategy)
        return {
            "symbol": inst.symbol,
            "strategy": strategy,
            "params": list(spec.defaults),
            "windows": [w for w in ("full", "is", "oos") if rows and f"{w}_sharpe" in rows[0]],
            "rows": rows,
        }

    def paper(self) -> dict[str, Any]:
        u = self._universe()
        ledger = load_ledger(self.db_path)
        names = {i.symbol: i.name for i in u.instruments}
        if ledger["nav"].empty:
            return {"available": False, "init_cash": u.paper.init_cash, "runs": [], "positions": [], "fills": [], "signals": []}
        nav = ledger["nav"].sort_values(["run_date", "symbol"])
        runs = [
            {"run_date": run_date, "total": _num(group["value"].sum())}
            for run_date, group in nav.groupby("run_date", sort=True)
        ]
        last_run = runs[-1]["run_date"]
        sleeves = ledger["sleeves"].set_index("symbol")
        signals = ledger["signals"].sort_values("bar_date")
        latest_signal = signals.groupby("symbol").tail(1).set_index("symbol")
        positions = []
        for _, row in nav[nav["run_date"] == last_run].iterrows():
            sym = row["symbol"]
            sig = latest_signal.loc[sym] if sym in latest_signal.index else None
            positions.append(
                {
                    "symbol": sym,
                    "name": names.get(sym, sym),
                    "bar_date": row["bar_date"],
                    "close": _num(row["close"]),
                    "cash": _num(row["cash"]),
                    "shares": _num(row["shares"]),
                    "value": _num(row["value"]),
                    "init_cash": _num(sleeves.loc[sym, "init_cash"]) if sym in sleeves.index else None,
                    "holding": bool(row["shares"] > 0),
                    "target": bool(sig["target"]) if sig is not None else None,
                    "signal_status": sig["status"] if sig is not None else None,
                    "detail": json.loads(sig["detail"]) if sig is not None else {},
                }
            )
        fills = [
            {**{k: (_num(v) if isinstance(v, float) else v) for k, v in f.items()}, "name": names.get(f["symbol"], f["symbol"])}
            for f in ledger["fills"].sort_values("id", ascending=False).to_dict(orient="records")
        ]
        return {
            "available": True,
            "init_cash": _num(sleeves["init_cash"].sum()),
            "strategy": {"name": u.paper.strategy, "params": u.paper.params},
            "runs": runs,
            "positions": positions,
            "fills": fills,
        }
