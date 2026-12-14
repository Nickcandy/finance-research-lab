"""Deterministic technical analysis on daily bars.

Everything here is computed from prices; no LLM is involved, so every number can be
reproduced and explained. The output is research reference, not trading advice:

- indicators: MA, MACD, RSI, Bollinger, ATR, volume ratio
- trend state and bullish / bearish signals with plain-language reasons
- support / resistance from clustered swing highs and lows
- reference stop levels (ATR-based and level-based) for both directions
- "similar setup" statistics: in this stock's own history, what happened after days whose
  technical state matched today's (forward returns and a +/-2 ATR bracket hit rate)
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import mean, median
from typing import Any, Sequence

from .price_history import DailyBar

MIN_BARS = 60
HORIZONS = (5, 10, 20)
BRACKET_ATR = 2.0
BRACKET_MAX_DAYS = 20
LOW_SAMPLE_THRESHOLD = 20
MATCH_SPACING = 5
DISCLAIMER = (
    "技术面数据仅为基于历史价格的统计与参考价位，不构成买卖建议；"
    "历史相似形态的表现不代表未来，样本少时尤其不可靠。"
)


@dataclass(frozen=True)
class Indicators:
    ma5: list[float | None]
    ma10: list[float | None]
    ma20: list[float | None]
    ma60: list[float | None]
    dif: list[float | None]
    dea: list[float | None]
    macd_hist: list[float | None]
    rsi14: list[float | None]
    boll_mid: list[float | None]
    boll_upper: list[float | None]
    boll_lower: list[float | None]
    atr14: list[float | None]
    volume_ratio: list[float | None]


def analyze(symbol: str, bars: Sequence[DailyBar], *, chart_bars: int = 120) -> dict[str, Any]:
    if len(bars) < MIN_BARS:
        raise ValueError(f"{symbol} 只有 {len(bars)} 根日线，至少需要 {MIN_BARS} 根")
    ind = compute_indicators(bars)
    last = len(bars) - 1
    close = bars[last].close
    atr = ind.atr14[last] or 0.0
    trend = _trend(ind, last, close)
    signals = _signals(bars, ind, last)
    levels = support_resistance(bars, atr)
    supports = [level for level in levels if level["price"] < close][:3]
    resistances = [level for level in levels if level["price"] > close][:3]
    stops = _reference_stops(close, atr, supports, resistances)
    stats = similar_setup_stats(bars, ind)
    bullish = sum(1 for s in signals if s["bias"] == "bullish")
    bearish = sum(1 for s in signals if s["bias"] == "bearish")
    return {
        "symbol": symbol,
        "as_of": bars[last].date,
        "close": round(close, 3),
        "pct_chg": bars[last].pct_chg,
        "returns": {
            f"{n}d": _pct(close, bars[last - n].close) for n in (5, 20, 60) if last - n >= 0
        },
        "indicators": {
            "ma5": _r(ind.ma5[last]),
            "ma10": _r(ind.ma10[last]),
            "ma20": _r(ind.ma20[last]),
            "ma60": _r(ind.ma60[last]),
            "dif": _r(ind.dif[last], 4),
            "dea": _r(ind.dea[last], 4),
            "macd_hist": _r(ind.macd_hist[last], 4),
            "rsi14": _r(ind.rsi14[last], 1),
            "boll_upper": _r(ind.boll_upper[last]),
            "boll_mid": _r(ind.boll_mid[last]),
            "boll_lower": _r(ind.boll_lower[last]),
            "atr14": _r(atr),
            "atr_pct": _r(atr / close * 100 if close else None, 2),
            "volume_ratio": _r(ind.volume_ratio[last], 2),
        },
        "trend": trend,
        "signals": signals,
        "bias": {
            "bullish_count": bullish,
            "bearish_count": bearish,
            "label": "偏多" if bullish > bearish else "偏空" if bearish > bullish else "中性",
        },
        "supports": supports,
        "resistances": resistances,
        "stops": stops,
        "similar_setups": stats,
        "chart": [
            {
                "date": bar.date,
                "open": bar.open,
                "high": bar.high,
                "low": bar.low,
                "close": bar.close,
                "volume": bar.volume,
                "ma20": _r(ind.ma20[i]),
                "ma60": _r(ind.ma60[i]),
            }
            for i, bar in enumerate(bars)
            if i > last - chart_bars
        ],
        "disclaimer": DISCLAIMER,
    }


# ---- indicators ------------------------------------------------------------


def compute_indicators(bars: Sequence[DailyBar]) -> Indicators:
    closes = [bar.close for bar in bars]
    volumes = [bar.volume for bar in bars]
    ema12 = _ema(closes, 12)
    ema26 = _ema(closes, 26)
    dif = [a - b for a, b in zip(ema12, ema26)]
    dea = _ema(dif, 9)
    hist = [2 * (d - e) for d, e in zip(dif, dea)]
    mid = _sma(closes, 20)
    std = _rolling_std(closes, 20)
    upper = [m + 2 * s if m is not None and s is not None else None for m, s in zip(mid, std)]
    lower = [m - 2 * s if m is not None and s is not None else None for m, s in zip(mid, std)]
    volume_ma5 = _sma(volumes, 5)
    # ratio against the previous 5 days, so today's own volume does not dilute it
    volume_ratio: list[float | None] = [None]
    for i in range(1, len(volumes)):
        base = volume_ma5[i - 1]
        volume_ratio.append(volumes[i] / base if base else None)
    warm = 34  # EMA26 + DEA9 warm-up; earlier MACD values are not meaningful
    return Indicators(
        ma5=_sma(closes, 5),
        ma10=_sma(closes, 10),
        ma20=mid,
        ma60=_sma(closes, 60),
        dif=[v if i >= warm else None for i, v in enumerate(dif)],
        dea=[v if i >= warm else None for i, v in enumerate(dea)],
        macd_hist=[v if i >= warm else None for i, v in enumerate(hist)],
        rsi14=_rsi(closes, 14),
        boll_mid=mid,
        boll_upper=upper,
        boll_lower=lower,
        atr14=_atr(bars, 14),
        volume_ratio=volume_ratio,
    )


def _sma(values: Sequence[float], n: int) -> list[float | None]:
    out: list[float | None] = []
    total = 0.0
    for i, value in enumerate(values):
        total += value
        if i >= n:
            total -= values[i - n]
        out.append(total / n if i >= n - 1 else None)
    return out


def _ema(values: Sequence[float], n: int) -> list[float]:
    alpha = 2 / (n + 1)
    out: list[float] = []
    for i, value in enumerate(values):
        out.append(value if i == 0 else alpha * value + (1 - alpha) * out[-1])
    return out


def _rolling_std(values: Sequence[float], n: int) -> list[float | None]:
    out: list[float | None] = []
    for i in range(len(values)):
        if i < n - 1:
            out.append(None)
            continue
        window = values[i - n + 1 : i + 1]
        m = sum(window) / n
        out.append((sum((v - m) ** 2 for v in window) / n) ** 0.5)
    return out


def _rsi(closes: Sequence[float], n: int) -> list[float | None]:
    out: list[float | None] = [None]
    gain = loss = 0.0
    for i in range(1, len(closes)):
        change = closes[i] - closes[i - 1]
        up, down = max(change, 0.0), max(-change, 0.0)
        if i <= n:
            gain += up / n
            loss += down / n
            out.append(None if i < n else _rsi_value(gain, loss))
        else:  # Wilder smoothing
            gain = (gain * (n - 1) + up) / n
            loss = (loss * (n - 1) + down) / n
            out.append(_rsi_value(gain, loss))
    return out


def _rsi_value(gain: float, loss: float) -> float:
    if loss == 0:
        return 100.0 if gain > 0 else 50.0
    return 100 - 100 / (1 + gain / loss)


def _atr(bars: Sequence[DailyBar], n: int) -> list[float | None]:
    out: list[float | None] = []
    atr: float | None = None
    trs: list[float] = []
    for i, bar in enumerate(bars):
        prev = bars[i - 1].close if i else bar.close
        tr = max(bar.high - bar.low, abs(bar.high - prev), abs(bar.low - prev))
        trs.append(tr)
        if i < n - 1:
            out.append(None)
        elif i == n - 1:
            atr = sum(trs) / n
            out.append(atr)
        else:
            assert atr is not None
            atr = (atr * (n - 1) + tr) / n
            out.append(atr)
    return out


# ---- interpretation ----------------------------------------------------------


def _trend(ind: Indicators, i: int, close: float) -> dict[str, Any]:
    ma5, ma10, ma20, ma60 = ind.ma5[i], ind.ma10[i], ind.ma20[i], ind.ma60[i]
    if None in (ma5, ma10, ma20, ma60):
        return {"state": "unknown", "label": "数据不足", "reason": "均线尚未形成"}
    if ma5 > ma10 > ma20 > ma60 and close > ma20:  # type: ignore[operator]
        return {"state": "up", "label": "多头排列", "reason": "MA5>MA10>MA20>MA60，收盘在 MA20 上方"}
    if ma5 < ma10 < ma20 < ma60 and close < ma20:  # type: ignore[operator]
        return {"state": "down", "label": "空头排列", "reason": "MA5<MA10<MA20<MA60，收盘在 MA20 下方"}
    side = "上方" if close > ma20 else "下方"  # type: ignore[operator]
    return {"state": "range", "label": "震荡", "reason": f"均线交织，收盘在 MA20 {side}"}


def _signals(bars: Sequence[DailyBar], ind: Indicators, i: int) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    close = bars[i].close

    def add(bias: str, name: str, detail: str) -> None:
        out.append({"bias": bias, "name": name, "detail": detail})

    for back in range(0, 3):  # cross in the last three sessions
        j = i - back
        if j < 1 or ind.dif[j] is None or ind.dif[j - 1] is None:
            continue
        before = ind.dif[j - 1] - ind.dea[j - 1]  # type: ignore[operator]
        now = ind.dif[j] - ind.dea[j]  # type: ignore[operator]
        when = "今日" if back == 0 else f"{back} 个交易日前"
        if before <= 0 < now:
            add("bullish", "MACD 金叉", f"{when} DIF 上穿 DEA")
            break
        if before >= 0 > now:
            add("bearish", "MACD 死叉", f"{when} DIF 下穿 DEA")
            break
    rsi = ind.rsi14[i]
    if rsi is not None and rsi >= 70:
        add("bearish", "RSI 超买", f"RSI14={rsi:.0f}，短线过热，回撤风险上升")
    elif rsi is not None and rsi <= 30:
        add("bullish", "RSI 超卖", f"RSI14={rsi:.0f}，短线超跌，存在反弹可能")
    if ind.boll_upper[i] is not None and close > ind.boll_upper[i]:  # type: ignore[operator]
        add("bearish", "突破布林上轨", "价格偏离均值较远，追高风险大")
    if ind.boll_lower[i] is not None and close < ind.boll_lower[i]:  # type: ignore[operator]
        add("bullish", "跌破布林下轨", "价格偏离均值较远，存在均值回归可能")
    ma20 = ind.ma20[i]
    if ma20 is not None and i >= 1 and ind.ma20[i - 1] is not None:
        if bars[i - 1].close <= ind.ma20[i - 1] < close:  # type: ignore[operator]
            add("bullish", "站上 MA20", "收盘重新站上 20 日均线")
        elif bars[i - 1].close >= ind.ma20[i - 1] > close:  # type: ignore[operator]
            add("bearish", "跌破 MA20", "收盘跌破 20 日均线")
    ratio = ind.volume_ratio[i]
    change = bars[i].pct_chg if bars[i].pct_chg is not None else _pct(close, bars[i - 1].close)
    if ratio is not None and ratio >= 2 and change is not None:
        if change > 0:
            add("bullish", "放量上涨", f"成交量为前 5 日均量的 {ratio:.1f} 倍")
        elif change < 0:
            add("bearish", "放量下跌", f"成交量为前 5 日均量的 {ratio:.1f} 倍")
    window = bars[max(0, i - 20) : i]
    if window and close > max(bar.high for bar in window):
        add("bullish", "创 20 日新高", "收盘突破近 20 个交易日最高价")
    if window and close < min(bar.low for bar in window):
        add("bearish", "创 20 日新低", "收盘跌破近 20 个交易日最低价")
    return out


def support_resistance(
    bars: Sequence[DailyBar], atr: float, *, lookback: int = 250, pivot: int = 5
) -> list[dict[str, Any]]:
    """Cluster swing highs/lows into price levels, strongest first within each side."""

    recent = list(bars[-lookback:])
    points: list[tuple[float, str]] = []
    for i in range(pivot, len(recent) - pivot):
        window = recent[i - pivot : i + pivot + 1]
        if recent[i].high == max(bar.high for bar in window):
            points.append((recent[i].high, recent[i].date))
        if recent[i].low == min(bar.low for bar in window):
            points.append((recent[i].low, recent[i].date))
    if not points:
        return []
    close = recent[-1].close
    tolerance = max(atr * 0.5, close * 0.01)
    points.sort()
    clusters: list[list[tuple[float, str]]] = [[points[0]]]
    for price, date in points[1:]:
        if price - clusters[-1][-1][0] <= tolerance:
            clusters[-1].append((price, date))
        else:
            clusters.append([(price, date)])
    levels = []
    for cluster in clusters:
        price = sum(p for p, _ in cluster) / len(cluster)
        levels.append(
            {
                "price": round(price, 3),
                "touches": len(cluster),
                "last_touched": max(date for _, date in cluster),
                "distance_pct": _pct(price, close),
            }
        )
    # nearest first; the caller splits into supports (below) and resistances (above)
    levels.sort(key=lambda level: abs(level["price"] - close))
    return levels


def _reference_stops(
    close: float,
    atr: float,
    supports: list[dict[str, Any]],
    resistances: list[dict[str, Any]],
) -> dict[str, Any]:
    long_atr = close - 2 * atr
    short_atr = close + 2 * atr
    long_level = supports[0]["price"] - 0.5 * atr if supports else None
    short_level = resistances[0]["price"] + 0.5 * atr if resistances else None
    target_up = resistances[0]["price"] if resistances else None
    target_down = supports[0]["price"] if supports else None

    def ratio(reward: float | None, risk: float) -> float | None:
        if reward is None or risk <= 0:
            return None
        return round(reward / risk, 2)

    long_stop = max(v for v in (long_atr, long_level) if v is not None)
    short_stop = min(v for v in (short_atr, short_level) if v is not None)
    return {
        "long": {
            "atr_stop": round(long_atr, 3),
            "level_stop": _r(long_level),
            "reference_stop": round(long_stop, 3),
            "stop_distance_pct": _pct(long_stop, close),
            "first_target": target_up,
            "reward_risk": ratio(
                (target_up - close) if target_up else None, close - long_stop
            ),
            "note": "参考止损取 2 倍 ATR 与最近支撑下方 0.5 ATR 中较近者",
        },
        "short": {
            "atr_stop": round(short_atr, 3),
            "level_stop": _r(short_level),
            "reference_stop": round(short_stop, 3),
            "stop_distance_pct": _pct(short_stop, close),
            "first_target": target_down,
            "reward_risk": ratio(
                (close - target_down) if target_down else None, short_stop - close
            ),
            "note": "A 股做空需融券且标的有限；此处仅作偏空情景的风险参考",
        },
    }


# ---- similar-setup statistics ---------------------------------------------------


def _state(bars: Sequence[DailyBar], ind: Indicators, i: int) -> tuple[Any, ...] | None:
    values = (ind.ma20[i], ind.ma60[i], ind.macd_hist[i], ind.rsi14[i])
    if any(value is None for value in values):
        return None
    ma20, ma60, hist, rsi = values
    close = bars[i].close
    rsi_bucket = 0 if rsi < 40 else 2 if rsi > 60 else 1  # type: ignore[operator]
    return (close > ma20, ma20 > ma60, hist > 0, rsi_bucket)  # type: ignore[operator]


def describe_state(state: tuple[Any, ...]) -> str:
    above, rising, hist_pos, rsi_bucket = state
    return "，".join(
        [
            "收盘在 MA20 上方" if above else "收盘在 MA20 下方",
            "MA20 高于 MA60" if rising else "MA20 低于 MA60",
            "MACD 柱为正" if hist_pos else "MACD 柱为负",
            ("RSI<40", "RSI 40–60", "RSI>60")[rsi_bucket],
        ]
    )


def similar_setup_stats(bars: Sequence[DailyBar], ind: Indicators) -> dict[str, Any]:
    last = len(bars) - 1
    today = _state(bars, ind, last)
    if today is None:
        return {"available": False, "reason": "指标尚未形成，无法匹配历史形态"}
    # A state usually persists for several days in a row; counting each of those days would
    # inflate the sample with near-duplicates, so matches are kept at least MATCH_SPACING apart.
    matches: list[int] = []
    for i in range(last):
        if _state(bars, ind, i) == today and (not matches or i - matches[-1] >= MATCH_SPACING):
            matches.append(i)
    horizons: dict[str, Any] = {}
    for n in HORIZONS:
        returns = [_pct(bars[i + n].close, bars[i].close) for i in matches if i + n <= last]
        returns = [r for r in returns if r is not None]
        horizons[f"{n}d"] = _distribution(returns)
    bracket = _bracket_outcomes(bars, ind, matches, last)
    sample = horizons[f"{HORIZONS[0]}d"]["samples"]
    return {
        "available": True,
        "condition": describe_state(today),
        "matched_days": len(matches),
        "forward_returns": horizons,
        "bracket": bracket,
        "low_sample": sample < LOW_SAMPLE_THRESHOLD,
        "method": (
            f"在本股近 {len(bars)} 个交易日中寻找与今日技术状态相同的日子"
            f"（相邻样本至少间隔 {MATCH_SPACING} 个交易日），统计之后 N 日涨跌；"
            f"区间胜率指以当日收盘价为基准，{BRACKET_MAX_DAYS} 个交易日内先触及 +{BRACKET_ATR:g}ATR "
            f"还是先触及 −{BRACKET_ATR:g}ATR（同日都触及按止损计）"
        ),
    }


def _bracket_outcomes(
    bars: Sequence[DailyBar], ind: Indicators, matches: list[int], last: int
) -> dict[str, Any]:
    long_wins = long_losses = short_wins = short_losses = timeouts = 0
    for i in matches:
        atr = ind.atr14[i]
        if not atr or i + 1 > last:
            continue
        entry = bars[i].close
        up, down = entry + BRACKET_ATR * atr, entry - BRACKET_ATR * atr
        outcome = None
        for j in range(i + 1, min(i + BRACKET_MAX_DAYS, last) + 1):
            hit_up, hit_down = bars[j].high >= up, bars[j].low <= down
            if hit_up and hit_down:
                outcome = "both"
                break
            if hit_up:
                outcome = "up"
                break
            if hit_down:
                outcome = "down"
                break
        if outcome is None:
            if i + BRACKET_MAX_DAYS <= last:
                timeouts += 1
            continue  # unresolved and still inside the window: not counted
        # long: win on "up"; short: win on "down"; a same-day double touch is a loss for both
        long_wins += outcome == "up"
        long_losses += outcome in ("down", "both")
        short_wins += outcome == "down"
        short_losses += outcome in ("up", "both")
    long_total = long_wins + long_losses
    short_total = short_wins + short_losses
    return {
        "long_win_rate": _rate(long_wins, long_total),
        "short_win_rate": _rate(short_wins, short_total),
        "resolved": long_total,
        "timeouts": timeouts,
    }


def _distribution(returns: list[float]) -> dict[str, Any]:
    if not returns:
        return {"samples": 0, "up_probability": None, "mean": None, "median": None,
                "worst": None, "best": None}
    return {
        "samples": len(returns),
        "up_probability": _rate(sum(1 for r in returns if r > 0), len(returns)),
        "mean": round(mean(returns), 2),
        "median": round(median(returns), 2),
        "worst": round(min(returns), 2),
        "best": round(max(returns), 2),
    }


def _rate(wins: int, total: int) -> float | None:
    return round(wins / total * 100, 1) if total else None


def _pct(value: float | None, base: float | None) -> float | None:
    if value is None or not base:
        return None
    return round((value / base - 1) * 100, 2)


def _r(value: float | None, digits: int = 3) -> float | None:
    return None if value is None else round(value, digits)
