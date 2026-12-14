"""Trend-following strategies.

Every strategy maps a daily close series to a boolean *target position*: ``True`` means
"hold" decided at the close of that day. The backtester is responsible for trading on the
next bar, so strategies only ever look at data up to and including the current close.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from itertools import product
from typing import Any

import numpy as np
import pandas as pd


def ma_filter(close: pd.Series, window: int = 200) -> pd.Series:
    """Hold while the close is above its ``window``-day simple moving average."""

    if window < 2:
        raise ValueError("window must be >= 2")
    ma = close.rolling(window, min_periods=window).mean()
    return (close > ma).fillna(False).astype(bool).rename("target")


def donchian(close: pd.Series, entry: int = 100, exit: int = 50) -> pd.Series:
    """Donchian breakout on closes.

    Enter when the close exceeds the highest close of the previous ``entry`` days; leave
    when it falls below the lowest close of the previous ``exit`` days.
    """

    if entry < 2 or exit < 2:
        raise ValueError("entry and exit must be >= 2")
    upper = close.rolling(entry, min_periods=entry).max().shift(1).to_numpy()
    lower = close.rolling(exit, min_periods=exit).min().shift(1).to_numpy()
    values = close.to_numpy()
    held = np.zeros(len(values), dtype=bool)
    holding = False
    for i, price in enumerate(values):
        if not holding and not np.isnan(upper[i]) and price > upper[i]:
            holding = True
        elif holding and not np.isnan(lower[i]) and price < lower[i]:
            holding = False
        held[i] = holding
    return pd.Series(held, index=close.index, name="target")


@dataclass(frozen=True)
class StrategySpec:
    name: str
    label: str
    func: Callable[..., pd.Series]
    defaults: dict[str, int]
    grid: dict[str, list[int]]

    def signal(self, close: pd.Series, **params: Any) -> pd.Series:
        merged = {**self.defaults, **params}
        return self.func(close, **merged)

    def param_grid(self) -> list[dict[str, int]]:
        keys = list(self.grid)
        combos = [dict(zip(keys, values)) for values in product(*(self.grid[k] for k in keys))]
        if self.name == "donchian":
            combos = [c for c in combos if c["exit"] < c["entry"]]
        return combos


STRATEGIES: dict[str, StrategySpec] = {
    "ma": StrategySpec(
        name="ma",
        label="均线过滤",
        func=ma_filter,
        defaults={"window": 200},
        grid={"window": list(range(60, 261, 20))},
    ),
    "donchian": StrategySpec(
        name="donchian",
        label="唐奇安突破",
        func=donchian,
        defaults={"entry": 100, "exit": 50},
        grid={"entry": [40, 60, 80, 100, 120, 160, 200], "exit": [20, 30, 40, 60, 80, 100]},
    ),
}


def get_strategy(name: str) -> StrategySpec:
    try:
        return STRATEGIES[name]
    except KeyError as exc:
        raise ValueError(f"unknown strategy {name!r}; choose from {sorted(STRATEGIES)}") from exc
