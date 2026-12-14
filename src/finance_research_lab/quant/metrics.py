"""Performance metrics computed from an equity curve (independent of vectorbt)."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import pandas as pd

METRIC_LABELS = {
    "start": "开始",
    "end": "结束",
    "total_return": "总收益",
    "cagr": "年化收益",
    "ann_vol": "年化波动",
    "sharpe": "夏普比率",
    "max_drawdown": "最大回撤",
    "calmar": "卡玛比率",
    "exposure": "持仓时间占比",
    "trades_per_year": "每年交易次数",
}


@dataclass(frozen=True)
class Metrics:
    start: str
    end: str
    total_return: float
    cagr: float
    ann_vol: float
    sharpe: float
    max_drawdown: float
    calmar: float
    exposure: float
    trades_per_year: float

    def as_dict(self) -> dict[str, float | str]:
        return asdict(self)


def drawdown(equity: pd.Series) -> pd.Series:
    return equity / equity.cummax() - 1.0


def compute_metrics(
    equity: pd.Series,
    *,
    periods_per_year: int,
    position: pd.Series | None = None,
    trades: int = 0,
) -> Metrics:
    """Summarise an equity curve.

    ``cagr`` uses calendar time between the first and last bar; ``ann_vol`` and ``sharpe``
    (risk-free rate 0) annualise daily returns with ``periods_per_year`` (252 for A-shares,
    365 for crypto).
    """

    equity = equity.dropna()
    if len(equity) < 2:
        raise ValueError("need at least two equity points")
    returns = equity.pct_change().dropna()
    years = max((equity.index[-1] - equity.index[0]).days / 365.25, 1e-9)
    total = equity.iloc[-1] / equity.iloc[0] - 1.0
    cagr = (equity.iloc[-1] / equity.iloc[0]) ** (1.0 / years) - 1.0
    std = returns.std(ddof=1)
    ann_vol = float(std * math.sqrt(periods_per_year)) if len(returns) > 1 else 0.0
    sharpe = float(returns.mean() * periods_per_year / ann_vol) if ann_vol > 0 else 0.0
    mdd = float(drawdown(equity).min())
    calmar = float(cagr / abs(mdd)) if mdd < 0 else 0.0
    exposure = float(position.reindex(equity.index).fillna(False).astype(float).mean()) if position is not None else 1.0
    return Metrics(
        start=equity.index[0].strftime("%Y-%m-%d"),
        end=equity.index[-1].strftime("%Y-%m-%d"),
        total_return=float(total),
        cagr=float(cagr),
        ann_vol=ann_vol,
        sharpe=sharpe,
        max_drawdown=mdd,
        calmar=calmar,
        exposure=exposure,
        trades_per_year=float(trades / years),
    )


def format_metric(name: str, value: float | str) -> str:
    if isinstance(value, str):
        return value
    if name in {"total_return", "cagr", "ann_vol", "max_drawdown", "exposure"}:
        return f"{value:.1%}"
    return f"{value:.2f}"
