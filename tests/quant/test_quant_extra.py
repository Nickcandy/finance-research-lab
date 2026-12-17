from datetime import date

import pandas as pd
import pytest

from finance_research_lab.quant.data import extra
from finance_research_lab.quant.data.extra import (
    ak_code,
    funding_daily,
    limit_stats,
    list_extra,
    load_fundamentals,
    parse_fear_greed,
    parse_fundamentals,
    parse_funding,
    parse_margin,
    parse_open_interest,
    parse_turnover,
    parse_valuation,
    perp_symbol,
    read_extra,
    report_period,
    sina_code,
    update_extra,
    upsert_extra,
)
from finance_research_lab.quant.universe import ExtraConfig, Instrument, Universe, load_universe

DAY_MS = 86_400_000
T0 = 1_700_000_000_000 - 1_700_000_000_000 % DAY_MS  # a UTC midnight


def test_codes():
    assert ak_code("600519.SH") == "600519"
    assert sina_code("000858.sz") == "sz000858"
    assert perp_symbol("SOL/USDT") == "SOL/USDT:USDT"
    assert perp_symbol("SOL/USDT:USDT") == "SOL/USDT:USDT"
    assert report_period(2026, 3) == "20260930"
    with pytest.raises(ValueError):
        ak_code("BTC/USDT")


def test_upsert_replaces_same_date_and_counts_added(tmp_path):
    first = pd.DataFrame({"date": pd.to_datetime(["2024-01-01", "2024-01-02"]), "v": [1, 2]})
    merged, added = upsert_extra("crypto_fear_greed", "market", first, tmp_path)
    assert added == 2
    second = pd.DataFrame({"date": pd.to_datetime(["2024-01-02", "2024-01-03"]), "v": [20, 3]})
    merged, added = upsert_extra("crypto_fear_greed", "market", second, tmp_path)
    assert added == 1
    assert merged["v"].tolist() == [1, 20, 3]
    assert read_extra("crypto_fear_greed", "market", tmp_path)["v"].tolist() == [1, 20, 3]
    assert list_extra(tmp_path) == [("crypto_fear_greed", "MARKET", 3, "2024-01-01", "2024-01-03")]


def test_parse_turnover_drops_suspended_days():
    raw = pd.DataFrame(
        {
            "date": ["2024-01-02", "2024-01-03"],
            "volume": [100.0, 0.0],
            "amount": [1000.0, 0.0],
            "outstanding_share": [1e6, 1e6],
            "turnover": [0.0001, 0.0],
        }
    )
    out = parse_turnover(raw)
    assert out["date"].tolist() == [pd.Timestamp("2024-01-02")]
    assert out["turnover"].iloc[0] == pytest.approx(0.0001)


def test_parse_valuation_renames_and_coerces():
    raw = pd.DataFrame(
        {
            "数据日期": ["2024-01-02"],
            "当日收盘价": ["10"],
            "当日涨跌幅": [1.0],
            "总市值": [1e9],
            "流通市值": [5e8],
            "总股本": [1e8],
            "流通股本": [5e7],
            "PE(TTM)": ["15.5"],
            "PE(静)": [16.0],
            "市净率": [2.0],
            "PEG值": [None],
            "市现率": [8.0],
            "市销率": [3.0],
        }
    )
    out = parse_valuation(raw)
    assert out.loc[0, "pe_ttm"] == pytest.approx(15.5)
    assert out.loc[0, "pb"] == 2.0
    assert pd.isna(out.loc[0, "peg"])


def test_parse_fundamentals_uses_announcement_date():
    raw = pd.DataFrame(
        {
            "股票代码": ["1", "600519"],
            "股票简称": ["平安银行", "贵州茅台"],
            "每股收益": [1.0, 50.0],
            "营业总收入-营业总收入": [1e9, 1e11],
            "营业总收入-同比增长": [5.0, 10.0],
            "营业总收入-季度环比增长": [1.0, 2.0],
            "净利润-净利润": [1e8, 5e10],
            "净利润-同比增长": [3.0, 12.0],
            "净利润-季度环比增长": [1.0, 2.0],
            "每股净资产": [10.0, 200.0],
            "净资产收益率": [8.0, 25.0],
            "每股经营现金流量": [1.0, 40.0],
            "销售毛利率": [None, 91.0],
            "所处行业": ["银行", "酿酒行业"],
            "最新公告日期": ["2024-10-20", None],
        }
    )
    out = parse_fundamentals(raw, "20240930")
    assert out["code"].tolist() == ["000001"]  # zero-padded; rows without a date dropped
    assert out.loc[0, "period"] == pd.Timestamp("2024-09-30")
    assert out.loc[0, "date"] == pd.Timestamp("2024-10-20")
    assert out.loc[0, "roe"] == 8.0


def test_parse_margin():
    raw = pd.DataFrame(
        {
            "日期": ["2024-01-02"],
            "融资余额": [15000.0],
            "融券余额": [800.0],
            "融资买入额": [700.0],
            "融券卖出额": [50.0],
            "证券公司数量": [96],
            "有融资融券负债的投资者数量": [None],
            "担保物总价值": [50000.0],
            "平均维持担保比例": [250.0],
        }
    )
    out = parse_margin(raw)
    assert out.loc[0, "financing_balance"] == 15000.0
    assert "证券公司数量" not in out.columns


def test_limit_stats():
    up = pd.DataFrame({"代码": ["a", "b", "c"], "连板数": [1, 3, 2]})
    broken = pd.DataFrame({"代码": ["d"]})
    down = pd.DataFrame({"代码": ["e", "f"]})
    row = limit_stats(date(2024, 1, 2), up, broken, down).iloc[0]
    assert (row["limit_up"], row["broken"], row["limit_down"]) == (3, 1, 2)
    assert row["broken_ratio"] == pytest.approx(0.25)
    assert (row["max_streak"], row["streak_2plus"]) == (3, 2)
    assert limit_stats(date(2024, 1, 1), pd.DataFrame(), pd.DataFrame(), pd.DataFrame()).empty
    # Edge of the source window: limit-down pool present, limit-up pool empty -> unavailable.
    assert limit_stats(date(2024, 1, 1), pd.DataFrame(), broken, down).empty


def test_funding_daily_sums_three_payments():
    rows = [{"timestamp": T0 + h * 3_600_000, "fundingRate": "0.0001"} for h in (0, 8, 16, 24)]
    daily = funding_daily(parse_funding(rows))
    assert daily["n"].tolist() == [3, 1]
    assert daily["funding_sum"].iloc[0] == pytest.approx(0.0003)


def test_open_interest_drops_current_day():
    today = pd.Timestamp(T0 + DAY_MS, unit="ms").date()
    rows = [
        {"timestamp": T0, "openInterestAmount": 10.0, "openInterestValue": 100.0},
        {"timestamp": T0 + DAY_MS, "openInterestAmount": 11.0, "openInterestValue": None},
    ]
    out = parse_open_interest(rows, today=today)
    assert len(out) == 1 and out.loc[0, "open_interest"] == 10.0


def test_parse_fear_greed_sorted():
    payload = {
        "data": [
            {
                "value": "6",
                "value_classification": "Extreme Fear",
                "timestamp": str(T0 // 1000 + 86400),
            },
            {"value": "40", "value_classification": "Fear", "timestamp": str(T0 // 1000)},
        ]
    }
    out = parse_fear_greed(payload)
    assert out["value"].tolist() == [40, 6]


class FakeFutures:
    id = "fake"

    def __init__(self):
        self.calls = 0
        self.markets = {"BTC/USDT:USDT": {}}

    def load_markets(self):
        return self.markets

    def parse8601(self, text):
        return int(pd.Timestamp(text).timestamp() * 1000)

    def fetch_funding_rate_history(self, symbol, since=None, limit=None):
        self.calls += 1
        rows = [{"timestamp": T0 + i * 8 * 3_600_000, "fundingRate": 0.0001} for i in range(6)]
        return [r for r in rows if r["timestamp"] >= since]

    def fetch_open_interest_history(self, symbol, timeframe, limit=None):
        return [{"timestamp": T0, "openInterestAmount": 1.0, "openInterestValue": 2.0}]


def test_update_extra_crypto_is_incremental_and_reports_errors(tmp_path, monkeypatch):
    futures = FakeFutures()
    monkeypatch.setattr(
        "finance_research_lab.quant.data.crypto.make_exchange", lambda name: futures
    )
    universe = Universe(
        instruments=(
            Instrument("BTC/USDT", "BTC", "crypto"),
            Instrument("DOGE/USDT", "DOGE", "crypto"),  # no perpetual in the fake exchange
        ),
        costs={},
        start_date="2023-01-01",
        extra=ExtraConfig(stock_index=None),
    )
    today = pd.Timestamp(T0 + 3 * DAY_MS, unit="ms").date()
    results = update_extra(
        universe, ["crypto_funding", "crypto_open_interest"], data_dir=tmp_path, today=today
    )
    by_key = {(r.dataset, r.key): r for r in results}
    assert by_key[("crypto_funding", "BTC/USDT")].rows == 6
    assert by_key[("crypto_open_interest", "BTC/USDT")].rows == 1
    assert "not listed" in by_key[("crypto_funding", "DOGE/USDT")].error

    again = update_extra(universe, ["crypto_funding"], data_dir=tmp_path, today=today)
    assert again[0].added == 0 and again[0].rows == 6


def test_unknown_dataset_rejected(tmp_path):
    universe = Universe(instruments=(), costs={})
    with pytest.raises(ValueError):
        update_extra(universe, ["nope"], data_dir=tmp_path)


def test_universe_extra_config(tmp_path):
    path = tmp_path / "u.yaml"
    path.write_text(
        'instruments: []\nextra:\n  stock_index: "000300"\n  stocks: [600519.sh]\n  crypto_derivatives: [sol/usdt]\n',
        encoding="utf-8",
    )
    cfg = load_universe(path).extra
    assert cfg.stock_index == "000300"
    assert cfg.stocks == ("600519.SH",)
    assert cfg.crypto_derivatives == ("SOL/USDT",)
    assert extra.stock_pool(load_universe(path)) == ["600519.SH"]
    assert load_universe("config/quant_universe.yaml").extra.stock_index == "000300"

    path.write_text("instruments: []\nextra:\n  stock_index: 000300\n", encoding="utf-8")
    with pytest.raises(ValueError, match="quoted"):
        load_universe(path)


def test_load_fundamentals_filters_to_a_shares(tmp_path):
    frame = pd.DataFrame(
        {
            "period": pd.Timestamp("2024-06-30"),
            "code": ["600519", "000001", "300750", "688981", "830799", "900901"],
            "date": pd.Timestamp("2024-08-30"),
        }
    )
    upsert_extra("a_share_fundamentals", "2024Q2", frame, tmp_path)
    assert load_fundamentals(tmp_path)["code"].tolist() == ["000001", "300750", "600519", "688981"]
    assert len(load_fundamentals(tmp_path, a_share_only=False)) == 6
