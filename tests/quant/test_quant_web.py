"""Quant pages of the web app: payloads and the /api/quant/* endpoints (synthetic data)."""

import json
from contextlib import contextmanager
from datetime import date
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen

import numpy as np
import pandas as pd
import pytest

from finance_research_lab.quant.backtest import Costs
from finance_research_lab.quant.data.store import load_instrument, write_raw_bars
from finance_research_lab.quant.paper import run_paper
from finance_research_lab.quant.universe import Instrument, PaperConfig, Universe
from finance_research_lab.quant.web import QuantDataMissing, QuantRequestError, QuantService
from finance_research_lab.web_api import create_server


def _universe():
    return Universe(
        instruments=(
            Instrument("510300.SH", "沪深300ETF", "etf", paper=True),
            Instrument("BTC/USDT", "比特币", "crypto"),
        ),
        costs={"etf": Costs(0.0001, 0.0005), "crypto": Costs(0.001, 0.0005)},
        split_date="2019-01-01",
        paper=PaperConfig(strategy="ma", params={"window": 50}, init_cash=1000.0),
    )


def _write_bars(data_dir, symbol="510300.SH"):
    rng = np.random.default_rng(7)
    dates = pd.bdate_range("2016-01-01", "2021-12-31")
    close = 10 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(dates))))
    frame = pd.DataFrame(
        {
            "date": dates,
            "open": close * (1 + rng.normal(0, 0.002, len(dates))),
            "high": close * 1.01,
            "low": close * 0.99,
            "close": close,
            "volume": 1.0,
            "amount": 1.0,
            "adj_factor": 1.0,
        }
    )
    write_raw_bars(symbol, frame, data_dir)


@pytest.fixture
def service(tmp_path):
    _write_bars(tmp_path)
    return QuantService(data_dir=tmp_path, universe=_universe())


def test_overview_reports_signals_and_missing_data(service):
    payload = service.overview()
    etf, btc = payload["instruments"]
    assert etf["available"] and etf["last_date"] == "2021-12-31"
    assert isinstance(etf["holding"], bool) and "distance" in etf["detail"]
    assert btc == {"symbol": "BTC/USDT", "name": "比特币", "kind": "crypto", "paper": False, "available": False}
    assert payload["signal_strategy"]["params"] == {"window": 50}
    assert {s["name"] for s in payload["strategies"]} == {"ma", "donchian"}


def test_backtest_payload_is_weekly_json_safe_and_split(service):
    payload = service.backtest("510300.sh", "ma", {"window": "60"})
    assert payload["params"] == {"window": 60}
    assert set(payload["metrics"]) == {"full", "is", "oos"}
    assert payload["series"][0]["equity"] == pytest.approx(1.0)
    dates = pd.to_datetime([row["date"] for row in payload["series"]])
    assert dates.to_series().diff().dropna().min() >= pd.Timedelta(days=1)
    assert payload["series"][-1]["date"] == "2021-12-31"  # last real bar, not a future Friday
    assert len(dates.to_period("W-FRI").unique()) == len(dates)  # one point per week
    assert all(row["drawdown"] <= 0 for row in payload["series"])
    json.dumps(payload, allow_nan=False)
    # weekly drawdown keeps the worst day of the week
    bars = load_instrument(service._instrument("510300.SH"), service.data_dir)
    assert min(r["drawdown"] for r in payload["series"]) == pytest.approx(
        payload["metrics"]["full"]["strategy"]["max_drawdown"]
    )
    assert len(bars) > len(payload["series"])


@pytest.mark.parametrize(
    ("strategy", "params", "message"),
    [
        ("nope", {}, "未知策略"),
        ("ma", {"span": "3"}, "未知参数"),
        ("ma", {"window": "x"}, "整数"),
        ("donchian", {"entry": "50", "exit": "60"}, "离场"),
    ],
)
def test_backtest_rejects_bad_requests(service, strategy, params, message):
    with pytest.raises(QuantRequestError, match=message):
        service.backtest("510300.SH", strategy, params)


def test_missing_bars_and_unknown_symbol(service):
    with pytest.raises(QuantDataMissing):
        service.backtest("BTC/USDT", "ma")
    with pytest.raises(QuantRequestError):
        service.backtest("600000.SH", "ma")


def test_sweep_is_cached_and_integer_params(service):
    first = service.sweep("510300.SH", "ma")
    assert first["windows"] == ["full", "is", "oos"]
    assert all(isinstance(row["window"], int) for row in first["rows"])
    assert service.sweep("510300.SH", "ma")["rows"] is first["rows"]


def test_paper_payload(service, tmp_path):
    assert service.paper()["available"] is False
    bars = load_instrument(service._instrument("510300.SH"), tmp_path)
    run_paper(service.universe, run_date=date(2021, 12, 31), db_path=service.db_path,
              bars_by_symbol={"510300.SH": bars})
    payload = service.paper()
    assert payload["available"] and payload["init_cash"] == pytest.approx(1000.0)
    assert payload["runs"][0]["run_date"] == "2021-12-31"
    position = payload["positions"][0]
    assert position["name"] == "沪深300ETF" and position["signal_status"] in {"pending", "no_trade"}
    json.dumps(payload, allow_nan=False)


@contextmanager
def _server(tmp_path, quant_service):
    server = create_server("127.0.0.1", 0, tmp_path / "radar.json", quant_service=quant_service)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _get(url):
    try:
        with urlopen(url, timeout=30) as resp:
            return resp.status, json.loads(resp.read())
    except HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_endpoints(service, tmp_path):
    with _server(tmp_path, service) as base:
        status, body = _get(f"{base}/api/quant/overview")
        assert status == 200 and body["instruments"][0]["symbol"] == "510300.SH"
        status, body = _get(f"{base}/api/quant/backtest?symbol=510300.SH&strategy=donchian&entry=60&exit=20")
        assert status == 200 and body["params"] == {"entry": 60, "exit": 20}
        status, body = _get(f"{base}/api/quant/backtest?symbol=510300.SH&strategy=donchian&entry=20&exit=60")
        assert status == 400 and body["error"] == "bad_request"
        status, body = _get(f"{base}/api/quant/backtest?symbol=BTC%2FUSDT&strategy=ma")
        assert status == 404 and body["error"] == "quant_data_missing"
        status, body = _get(f"{base}/api/quant/sweep?symbol=510300.SH&strategy=ma")
        assert status == 200 and body["rows"]
        status, body = _get(f"{base}/api/quant/paper")
        assert status == 200 and body["available"] is False
