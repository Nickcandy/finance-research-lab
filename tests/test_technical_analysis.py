from __future__ import annotations

import math
from datetime import date, datetime, timedelta

import pytest

from finance_research_lab.price_history import (
    DailyBar,
    last_session_close,
    load_daily_bars,
    normalize_symbol,
)
from finance_research_lab.technical_analysis import (
    analyze,
    compute_indicators,
    support_resistance,
)
from finance_research_lab.timeutil import SHANGHAI


def _bars(closes: list[float], *, spread: float = 0.02, volume: float = 1000.0) -> list[DailyBar]:
    start = date(2025, 1, 1)
    out = []
    prev = closes[0]
    for i, close in enumerate(closes):
        high = max(close, prev) * (1 + spread / 2)
        low = min(close, prev) * (1 - spread / 2)
        out.append(
            DailyBar(
                date=(start + timedelta(days=i)).isoformat(),
                open=prev,
                high=high,
                low=low,
                close=close,
                volume=volume,
                amount=volume * close,
                pct_chg=round((close / prev - 1) * 100, 2),
            )
        )
        prev = close
    return out


def _wave(n: int = 300) -> list[float]:
    return [20 + 3 * math.sin(i / 8) + i * 0.01 for i in range(n)]


def test_indicators_match_hand_computed_values() -> None:
    bars = _bars([float(v) for v in range(1, 41)])
    ind = compute_indicators(bars)
    assert ind.ma5[4] == pytest.approx(3.0)
    assert ind.ma5[3] is None
    assert ind.ma20[39] == pytest.approx(30.5)
    # a monotonic rise has no losing days
    assert ind.rsi14[39] == pytest.approx(100.0)
    assert ind.macd_hist[33] is None and ind.macd_hist[34] is not None


def test_uptrend_is_classified_with_bullish_bias() -> None:
    closes = [10 * (1.01 ** i) for i in range(120)]
    result = analyze("300308.SZ", _bars(closes))

    assert result["trend"]["state"] == "up"
    assert result["indicators"]["ma5"] > result["indicators"]["ma60"]
    assert result["stops"]["long"]["reference_stop"] < result["close"]
    assert result["stops"]["short"]["reference_stop"] > result["close"]
    assert any(s["name"] == "创 20 日新高" for s in result["signals"])
    assert result["disclaimer"]


def test_support_and_resistance_come_from_repeated_swing_levels() -> None:
    result = analyze("600000.SH", _bars(_wave()))
    close = result["close"]

    assert result["supports"] and result["resistances"]
    assert all(level["price"] < close for level in result["supports"])
    assert all(level["price"] > close for level in result["resistances"])
    # an oscillating series revisits the same highs/lows, so levels collect several touches
    assert max(level["touches"] for level in result["supports"] + result["resistances"]) >= 2


def test_similar_setup_statistics_are_spaced_and_bounded() -> None:
    result = analyze("600000.SH", _bars(_wave(400)))
    stats = result["similar_setups"]

    assert stats["available"] is True
    five = stats["forward_returns"]["5d"]
    assert 0 < five["samples"] <= stats["matched_days"]
    assert 0 <= five["up_probability"] <= 100
    assert five["worst"] <= five["median"] <= five["best"]
    bracket = stats["bracket"]
    if bracket["resolved"]:
        assert 0 <= bracket["long_win_rate"] <= 100
        assert 0 <= bracket["short_win_rate"] <= 100


def test_too_little_history_is_rejected() -> None:
    with pytest.raises(ValueError, match="至少需要"):
        analyze("600000.SH", _bars([10.0] * 30))


def test_support_resistance_handles_flat_series() -> None:
    assert isinstance(support_resistance(_bars([10.0] * 80), 0.1), list)


def test_symbol_normalization() -> None:
    assert normalize_symbol("600519") == "600519.SH"
    assert normalize_symbol("300308") == "300308.SZ"
    assert normalize_symbol("830799") == "830799.BJ"
    assert normalize_symbol("300308.sz") == "300308.SZ"


def test_last_session_close_skips_weekends_and_pre_close() -> None:
    saturday = datetime(2026, 7, 18, 10, tzinfo=SHANGHAI)
    assert last_session_close(saturday) == datetime(2026, 7, 17, 15, 30, tzinfo=SHANGHAI)
    monday_morning = datetime(2026, 7, 20, 10, tzinfo=SHANGHAI)
    assert last_session_close(monday_morning) == datetime(2026, 7, 17, 15, 30, tzinfo=SHANGHAI)
    monday_evening = datetime(2026, 7, 20, 16, tzinfo=SHANGHAI)
    assert last_session_close(monday_evening) == datetime(2026, 7, 20, 15, 30, tzinfo=SHANGHAI)


def test_daily_bars_are_cached_until_next_close_and_fall_back(tmp_path) -> None:
    calls: list[str] = []
    bars = _bars([10.0, 11.0])

    def broken(symbol: str, days: int) -> list[DailyBar]:
        calls.append("broken")
        raise RuntimeError("down")

    def working(symbol: str, days: int) -> list[DailyBar]:
        calls.append("working")
        return list(bars)

    evening = datetime(2026, 7, 20, 16, tzinfo=SHANGHAI)
    assert load_daily_bars("300308", 100, cache_dir=tmp_path, fetchers=(broken, working), now=evening) == bars
    assert calls == ["broken", "working"]
    # same evening: served from cache
    load_daily_bars("300308", 100, cache_dir=tmp_path, fetchers=(broken, working), now=evening)
    assert calls == ["broken", "working"]
    # next evening after close: refetched
    load_daily_bars(
        "300308", 100, cache_dir=tmp_path, fetchers=(working,), now=evening + timedelta(days=1)
    )
    assert calls[-1] == "working" and len(calls) == 3
