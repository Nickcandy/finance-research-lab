"""History, auth, static hosting, scheduling and usage endpoints of the web server."""

from __future__ import annotations

import copy
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from finance_research_lab.daily_radar_snapshot import write_daily_radar_snapshot
from finance_research_lab.event_sources import SHANGHAI
from finance_research_lab.llm.usage import LLMUsageSession, daily_usage_report
from finance_research_lab.radar_history import list_history, read_history
from finance_research_lab.watchlist_store import WatchlistStore, ensure_watchlist
from finance_research_lab.web_api import RadarScheduler, create_server

from test_web_api import _snapshot


def _snapshot_for(run_id: str, generated_at: str) -> dict[str, object]:
    payload = copy.deepcopy(_snapshot())
    payload["run"]["id"] = run_id  # type: ignore[index]
    payload["run"]["event_catalog_id"] = run_id  # type: ignore[index]
    payload["run"]["generated_at"] = generated_at  # type: ignore[index]
    return payload


@contextmanager
def _server(snapshot_path, **options):
    server = create_server("127.0.0.1", 0, snapshot_path, **options)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _call(url: str, *, method: str = "GET", body=None, cookie: str | None = None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    if cookie:
        headers["Cookie"] = cookie
    try:
        with urlopen(Request(url, method=method, data=data, headers=headers), timeout=5) as resp:
            return resp.status, resp.headers, resp.read()
    except HTTPError as exc:
        return exc.code, exc.headers, exc.read()


def test_every_written_snapshot_is_archived_and_listed(tmp_path) -> None:
    snapshot_path = tmp_path / "daily-radar.json"
    write_daily_radar_snapshot(
        _snapshot_for("20260716T120000+0800", "2026-07-16T12:00:00+08:00"), snapshot_path
    )
    write_daily_radar_snapshot(
        _snapshot_for("20260717T120000+0800", "2026-07-17T12:00:00+08:00"), snapshot_path
    )

    history = list_history(snapshot_path)
    assert [item["run_id"] for item in history] == [
        "20260717T120000+0800",
        "20260716T120000+0800",
    ]
    assert read_history(snapshot_path, "20260716T120000+0800")["run"]["id"] == (
        "20260716T120000+0800"
    )


def test_history_endpoints_serve_past_radars(tmp_path) -> None:
    snapshot_path = tmp_path / "daily-radar.json"
    for day in ("16", "17"):
        write_daily_radar_snapshot(
            _snapshot_for(f"202607{day}T120000+0800", f"2026-07-{day}T12:00:00+08:00"),
            snapshot_path,
        )

    with _server(snapshot_path) as base:
        status, _, body = _call(f"{base}/api/radars/history")
        assert status == 200
        assert len(json.loads(body)["items"]) == 2

        status, _, body = _call(f"{base}/api/radars/history/20260716T120000%2B0800")
        assert status == 200
        assert json.loads(body)["run"]["id"] == "20260716T120000+0800"

        status, _, body = _call(f"{base}/api/radars/history/20990101T000000%2B0800")
        assert status == 404
        assert json.loads(body)["error"] == "radar_not_found"


def test_existing_snapshot_is_backfilled_into_history_on_startup(tmp_path) -> None:
    snapshot_path = tmp_path / "daily-radar.json"
    snapshot_path.write_text(json.dumps(_snapshot()), encoding="utf-8")

    with _server(snapshot_path) as base:
        status, _, body = _call(f"{base}/api/radars/history")

    assert status == 200
    assert [item["run_id"] for item in json.loads(body)["items"]] == ["20260716T120000+0800"]


def test_password_protects_api_but_not_health(tmp_path) -> None:
    snapshot_path = tmp_path / "daily-radar.json"
    snapshot_path.write_text(json.dumps(_snapshot()), encoding="utf-8")

    with _server(snapshot_path, access_password="s3cret") as base:
        assert _call(f"{base}/api/health")[0] == 200
        assert _call(f"{base}/api/radars/latest")[0] == 401
        assert _call(f"{base}/api/radars/generate", method="POST")[0] == 401

        status, _, body = _call(f"{base}/api/auth/status")
        assert json.loads(body) == {"auth_required": True, "authenticated": False}

        status, _, _ = _call(f"{base}/api/auth/login", method="POST", body={"password": "nope"})
        assert status == 401

        status, headers, _ = _call(
            f"{base}/api/auth/login", method="POST", body={"password": "s3cret"}
        )
        assert status == 200
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        assert "HttpOnly" in headers["Set-Cookie"]

        status, _, body = _call(f"{base}/api/radars/latest", cookie=cookie)
        assert status == 200
        assert json.loads(body)["run"]["id"] == "20260716T120000+0800"


def test_without_password_api_is_open(tmp_path) -> None:
    with _server(tmp_path / "daily-radar.json") as base:
        status, _, body = _call(f"{base}/api/auth/status")
    assert json.loads(body) == {"auth_required": False, "authenticated": True}


def test_static_frontend_is_served_with_spa_fallback(tmp_path) -> None:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("nope", encoding="utf-8")

    with _server(tmp_path / "daily-radar.json", static_dir=dist) as base:
        status, headers, body = _call(f"{base}/assets/app.js")
        assert status == 200
        assert "immutable" in headers["Cache-Control"]
        assert body == b"console.log(1)"

        status, _, body = _call(f"{base}/events/evt_0123456789abcdef")
        assert status == 200
        assert body == b"<html>app</html>"

        status, _, body = _call(f"{base}/stocks/688365.SH")
        assert status == 200
        assert body == b"<html>app</html>"

        assert _call(f"{base}/assets/missing.js")[0] == 404
        assert _call(f"{base}/..%2Fsecret.txt")[0] == 404
        assert _call(f"{base}/api/unknown")[0] == 404


def test_scheduler_picks_next_shanghai_time() -> None:
    scheduler = RadarScheduler(None, RadarScheduler.parse("08:30, 20:00"))  # type: ignore[arg-type]
    now = datetime(2026, 7, 17, 9, 0, tzinfo=SHANGHAI)  # Friday
    assert scheduler.next_run(now) == datetime(2026, 7, 17, 20, 0, tzinfo=SHANGHAI)
    late = datetime(2026, 7, 17, 21, 0, tzinfo=SHANGHAI)
    assert scheduler.next_run(late) == datetime(2026, 7, 18, 8, 30, tzinfo=SHANGHAI)

    weekdays = RadarScheduler(  # type: ignore[arg-type]
        None, RadarScheduler.parse("08:30"), weekdays_only=True
    )
    assert weekdays.next_run(late) == datetime(2026, 7, 20, 8, 30, tzinfo=SHANGHAI)


@pytest.mark.parametrize("spec", ["", "25:00", "8", "08:61"])
def test_scheduler_rejects_bad_times(spec) -> None:
    with pytest.raises(ValueError):
        RadarScheduler.parse(spec)


def test_schedule_endpoint_reports_state(tmp_path) -> None:
    with _server(tmp_path / "daily-radar.json", schedule="08:30") as base:
        status, _, body = _call(f"{base}/api/schedule")
    payload = json.loads(body)
    assert status == 200
    assert payload["enabled"] is True
    assert payload["times"] == ["08:30"]
    assert payload["next_run"]


def test_usage_report_groups_by_day(tmp_path) -> None:
    store = tmp_path / "usage.sqlite3"
    session = LLMUsageSession(
        "test",
        store_path=store,
        now=lambda: datetime(2026, 7, 16, 10, tzinfo=SHANGHAI),
    )
    session.record_success(
        operation="x", model="deepseek-v4-pro", input_tokens=1_000_000, output_tokens=0
    )
    session.record_success(operation="x", model="unknown", input_tokens=10, output_tokens=10)

    rows = daily_usage_report(store)
    assert rows == [
        {
            "date": "2026-07-16",
            "call_count": 2,
            "input_tokens": 1_000_010,
            "output_tokens": 10,
            "cost_cny": 3.0,
            "unpriced_calls": 1,
            "failed_calls": 0,
        }
    ]
    assert daily_usage_report(tmp_path / "missing.sqlite3") == []
    # the report must not create or lock the database
    with sqlite3.connect(store) as connection:
        connection.execute("SELECT 1")


def test_watchlist_is_seeded_from_example_and_example_left_untouched(tmp_path) -> None:
    example = tmp_path / "watchlist.example.csv"
    example.write_text(
        "symbol,name,market,themes,thesis,risks,industry\n300308.SZ,中际旭创,A股,AI,,,\n",
        encoding="utf-8",
    )
    target = tmp_path / "watchlist.csv"
    universe = tmp_path / "universe.csv"
    universe.write_text(
        "symbol,name,market,industry,themes,business_summary,source\n"
        "300502.SZ,新易盛,A股,通信,AI,光模块,cache\n",
        encoding="utf-8",
    )

    ensure_watchlist(target, example)
    WatchlistStore(target, universe).add("300502.SZ")

    assert "300502.SZ" in target.read_text(encoding="utf-8")
    assert "300502.SZ" not in example.read_text(encoding="utf-8")


def test_stock_search_ranks_exact_and_prefix_matches_first(tmp_path) -> None:
    universe = tmp_path / "universe.csv"
    universe.write_text(
        "symbol,name,market,industry,themes,business_summary,source\n"
        "600001.SH,光大中际,A股,,,,cache\n"
        "300308.SZ,中际旭创,A股,,,,cache\n",
        encoding="utf-8",
    )
    store = WatchlistStore(tmp_path / "watchlist.csv", universe)

    assert [c.symbol for c in store.search("中际")] == ["300308.SZ", "600001.SH"]
    assert store.list() == []
