"""Value-investing study log: letters, lessons, valuation cards, and their endpoints."""

import json
from contextlib import contextmanager
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from finance_research_lab.value_store import StudyNotFound, StudyStore, StudyValidationError
from finance_research_lab.web_api import create_server


@pytest.fixture
def store(tmp_path):
    return StudyStore(tmp_path / "value" / "study.json", latest_letter_year=2025)


def test_empty_state(store):
    state = store.state()
    assert state["letter_years"] == [1977, 2025]
    assert state["letters"] == {} and state["lessons"] == {} and state["cards"] == []


def test_letter_progress_records_finish_date_once(store):
    first = store.update_letter(1977, {"status": "read", "summary": "Textiles are a tough business."})
    assert first["status"] == "read" and first["finished_on"]
    again = store.update_letter(1977, {"status": "carded", "notes": "theme 3"})
    assert again["finished_on"] == first["finished_on"]
    assert again["summary"] == "Textiles are a tough business." and again["notes"] == "theme 3"
    on_disk = json.loads(store.path.read_text(encoding="utf-8"))
    assert on_disk["letters"]["1977"]["status"] == "carded"


@pytest.mark.parametrize(
    ("year", "payload"),
    [(1976, {"status": "read"}), (2026, {"status": "read"}), (1990, {"status": "skimmed"}),
     (1990, {"summary": 3}), (1990, {"summary": "x" * 4001}), (1990, ["read"])],
)
def test_letter_validation(store, year, payload):
    with pytest.raises(StudyValidationError):
        store.update_letter(year, payload)


def test_lesson_answers_and_status(store):
    entry = store.update_lesson("moat", {"status": "doing", "answers": [" A ", "B"]})
    assert entry == {**entry, "status": "doing", "answers": ["A", "B"]}
    with pytest.raises(StudyValidationError):
        store.update_lesson("Bad Id!", {"status": "done"})
    with pytest.raises(StudyValidationError):
        store.update_lesson("moat", {"answers": "not a list"})


def test_cards_save_update_delete(store):
    card = store.save_card("wuxi", {"name": "药明康德", "inputs": {"market_cap": 1000}})
    assert card["created_at"] == card["updated_at"]
    updated = store.save_card("wuxi", {"name": "药明康德", "inputs": {"market_cap": 900}})
    assert updated["created_at"] == card["created_at"] and updated["inputs"]["market_cap"] == 900
    assert [c["id"] for c in store.state()["cards"]] == ["wuxi"]
    store.delete_card("wuxi")
    assert store.state()["cards"] == []
    with pytest.raises(StudyNotFound):
        store.delete_card("wuxi")
    with pytest.raises(StudyValidationError):
        store.save_card("Has Space", {"name": "x"})
    with pytest.raises(StudyValidationError):
        store.save_card("ok", {"name": ""})


@contextmanager
def _server(tmp_path, store):
    server = create_server("127.0.0.1", 0, tmp_path / "radar.json", quant_service=object(), study_store=store)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _call(url, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = Request(url, method=method, data=data, headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=5) as resp:
            return resp.status, json.loads(resp.read())
    except HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_endpoints(tmp_path, store):
    with _server(tmp_path, store) as base:
        assert _call(f"{base}/api/value/state")[1]["letter_years"] == [1977, 2025]
        status, body = _call(f"{base}/api/value/letters/1987", "PUT", {"status": "read", "summary": "Mr. Market"})
        assert status == 200 and body["summary"] == "Mr. Market"
        assert _call(f"{base}/api/value/letters/1950", "PUT", {"status": "read"})[0] == 400
        assert _call(f"{base}/api/value/lessons/moat", "PUT", {"status": "done"})[0] == 200
        status, body = _call(f"{base}/api/value/cards/csi300", "PUT", {"name": "沪深300"})
        assert status == 200 and body["id"] == "csi300"
        assert _call(f"{base}/api/value/cards/csi300", "DELETE")[0] == 200
        assert _call(f"{base}/api/value/cards/csi300", "DELETE")[0] == 404
        assert _call(f"{base}/api/value/nope", "PUT", {})[0] == 404
        state = _call(f"{base}/api/value/state")[1]
        assert state["letters"]["1987"]["status"] == "read" and state["lessons"]["moat"]["status"] == "done"
