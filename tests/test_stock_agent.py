from __future__ import annotations

import json
from contextlib import contextmanager
from threading import Thread
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from finance_research_lab.agents.tools import ToolRegistry, ToolSpec
from finance_research_lab.llm.base import LLMResponse
from finance_research_lab.stock_agent import (
    AgentDataConfig,
    AgentRunStore,
    build_stock_tools,
    run_stock_agent,
)
from finance_research_lab.web_api import AnalysisConfig, StockAgentService, create_server


def _call(call_id: str, name: str, arguments: dict) -> dict:
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments, ensure_ascii=False)},
    }


def _tool_turn(*calls: dict, content: str = "") -> LLMResponse:
    return LLMResponse(content=content, model="fake", raw={"content": content, "tool_calls": list(calls)})


def _answer(text: str) -> LLMResponse:
    return LLMResponse(content=text, model="fake", raw={"content": text})


class FakeClient:
    def __init__(self, responses: list[LLMResponse]) -> None:
        self.responses = list(responses)
        self.requests: list[dict] = []

    def tool_completion(self, **kwargs):
        self.requests.append(
            {**kwargs, "messages": json.loads(json.dumps(kwargs["messages"], ensure_ascii=False))}
        )
        if not self.responses:
            return _answer("兜底回答")
        return self.responses.pop(0)


def _registry(calls: list[tuple[str, dict]]) -> ToolRegistry:
    registry = ToolRegistry()

    def quote(symbol: str) -> dict:
        calls.append(("quote", {"symbol": symbol}))
        return {"summary": f"{symbol} 收盘 100", "close": 100}

    def broken(symbol: str) -> dict:
        raise RuntimeError("upstream down")

    registry.register(
        ToolSpec(
            "get_quote",
            "quote",
            {"type": "object", "properties": {"symbol": {"type": "string"}}, "required": ["symbol"]},
            quote,
        )
    )
    registry.register(
        ToolSpec(
            "get_broken",
            "always fails",
            {"type": "object", "properties": {"symbol": {"type": "string"}}},
            broken,
        )
    )
    return registry


def test_agent_loops_through_tool_calls_and_returns_answer() -> None:
    calls: list[tuple[str, dict]] = []
    client = FakeClient(
        [
            _tool_turn(_call("c1", "get_quote", {"symbol": "300308.SZ"}), content="先看行情"),
            _tool_turn(_call("c2", "get_broken", {"symbol": "300308.SZ"})),
            _answer("## 结论摘要\n收盘 100。"),
        ]
    )
    steps: list[dict] = []

    result = run_stock_agent(
        "中际旭创怎么样", client=client, registry=_registry(calls), symbol="300308.SZ",
        on_step=steps.append,
    )

    assert result.status == "succeeded"
    assert result.answer.startswith("## 结论摘要")
    assert result.tool_calls == 2
    assert calls == [("quote", {"symbol": "300308.SZ"})]
    tool_steps = [s for s in steps if s["type"] == "tool"]
    assert [s["status"] for s in tool_steps] == ["success", "error"]
    assert tool_steps[0]["summary"] == "300308.SZ 收盘 100"
    # the tool result and the failure were fed back to the model
    second_request = client.requests[1]["messages"]
    assert second_request[-1] == {
        "role": "tool",
        "tool_call_id": "c1",
        "content": json.dumps({"summary": "300308.SZ 收盘 100", "close": 100}, ensure_ascii=False),
    }
    third_request = client.requests[2]["messages"]
    assert "upstream down" in third_request[-1]["content"]
    assert "300308.SZ" in client.requests[0]["messages"][1]["content"]
    assert all(r["operation"] == "stock_agent" for r in client.requests)


def test_agent_stops_calling_tools_when_budget_is_spent() -> None:
    client = FakeClient(
        [_tool_turn(_call(f"c{i}", "get_quote", {"symbol": "600000.SH"})) for i in range(10)]
    )

    result = run_stock_agent(
        "查一下", client=client, registry=_registry([]), max_turns=3, max_tool_calls=10
    )

    assert result.status == "succeeded"
    assert result.turns == 3
    assert result.tool_calls == 2
    final = client.requests[-1]
    assert final["tool_choice"] == "none"
    assert "不要再调用工具" in final["messages"][-1]["content"]


def test_invalid_tool_arguments_are_reported_back_not_raised() -> None:
    bad = {"id": "c1", "type": "function", "function": {"name": "get_quote", "arguments": "{oops"}}
    unknown = _call("c2", "no_such_tool", {})
    client = FakeClient([_tool_turn(bad, unknown), _answer("完成")])
    steps: list[dict] = []

    result = run_stock_agent("x", client=client, registry=_registry([]), on_step=steps.append)

    assert result.answer == "完成"
    assert [s["status"] for s in steps if s["type"] == "tool"] == ["error", "error"]


def test_deepseek_reasoning_content_is_sent_back_with_tool_calls() -> None:
    turn = LLMResponse(
        content="",
        model="fake",
        raw={
            "content": "",
            "reasoning_content": "需要先看行情",
            "tool_calls": [_call("c1", "get_quote", {"symbol": "600000.SH"})],
        },
    )
    client = FakeClient([turn, _answer("好")])

    run_stock_agent("x", client=client, registry=_registry([]))

    assistant = client.requests[1]["messages"][-2]
    assert assistant["role"] == "assistant"
    assert assistant["reasoning_content"] == "需要先看行情"


def test_stock_tools_read_local_data(tmp_path) -> None:
    universe = tmp_path / "universe.csv"
    universe.write_text(
        "symbol,name,market,industry,themes,business_summary,source\n"
        "300308.SZ,中际旭创,A股,通信设备,AI;光模块,高速光模块研发与制造,cache\n",
        encoding="utf-8",
    )
    news_dir = tmp_path / "ths"
    news_dir.mkdir()
    (news_dir / "2026-07-16.json").write_text(
        json.dumps(
            {
                "items": [
                    {"headline": "中际旭创获大额订单", "body": "", "url": "u1",
                     "published_at": "2026-07-16T10:00:00+08:00"},
                    {"headline": "其他新闻", "body": "", "url": "u2",
                     "published_at": "2026-07-16T09:00:00+08:00"},
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    registry = build_stock_tools(
        AgentDataConfig(
            a_share_universe_path=universe,
            watchlist_path=tmp_path / "watchlist.csv",
            snapshot_path=tmp_path / "missing.json",
            event_cache_path=news_dir,
        )
    )
    names = {tool["function"]["name"] for tool in registry.to_openai_tools()}
    assert {"resolve_stock", "get_technical_analysis", "get_announcements", "search_news"} <= names

    assert registry.execute("resolve_stock", {"query": "中际"}).output["items"][0]["symbol"] == "300308.SZ"
    profile = registry.execute("get_company_profile", {"symbol": "300308"}).output
    assert profile["business_summary"] == "高速光模块研发与制造"
    news = registry.execute("search_news", {"keyword": "中际旭创"}).output
    assert [item["headline"] for item in news["items"]] == ["中际旭创获大额订单"]
    assert registry.execute("get_radar_view", {"symbol": "300308.SZ"}).output["summary"] == "暂无事件雷达日报"
    assert registry.execute("get_watchlist", {}).output["items"] == []


def test_agent_run_store_round_trip(tmp_path) -> None:
    store = AgentRunStore(tmp_path)
    run = store.create("问题", "300308.SZ")
    assert store.get(run["id"])["question"] == "问题"
    assert store.get("../etc/passwd") is None
    assert store.list(symbol="300308.SZ")[0]["id"] == run["id"]
    assert store.list(symbol="600000.SH") == []


@contextmanager
def _server(tmp_path, client):
    service = StockAgentService(
        tmp_path / "daily-radar.json",
        AnalysisConfig(),
        client_factory=lambda run_id: client,
        registry_factory=lambda: _registry([]),
    )
    server = create_server("127.0.0.1", 0, tmp_path / "daily-radar.json", agent_service=service)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _post(url: str, body: dict) -> tuple[int, dict]:
    request = Request(
        url,
        method="POST",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read())
    except HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _get(url: str) -> dict:
    with urlopen(url, timeout=5) as response:
        return json.loads(response.read())


def test_agent_api_runs_in_background_and_exposes_steps(tmp_path) -> None:
    client = FakeClient(
        [_tool_turn(_call("c1", "get_quote", {"symbol": "300308.SZ"})), _answer("答案")]
    )
    with _server(tmp_path, client) as base:
        status, run = _post(f"{base}/api/agent/runs", {"question": "看看", "symbol": "300308.sz"})
        assert status == 202
        assert run["symbol"] == "300308.SZ"

        deadline = monotonic() + 5
        while True:
            payload = _get(f"{base}/api/agent/runs/{run['id']}")
            if payload["status"] in ("succeeded", "failed") or monotonic() > deadline:
                break
            sleep(0.05)

        assert payload["status"] == "succeeded"
        assert payload["answer"] == "答案"
        assert [step["type"] for step in payload["steps"]] == ["tool", "answer"]
        assert _get(f"{base}/api/agent/runs?symbol=300308.SZ")["items"][0]["id"] == run["id"]

        assert _post(f"{base}/api/agent/runs", {"question": "  "})[0] == 422
        assert _post(f"{base}/api/agent/runs", {"question": "x", "symbol": "../../x"})[0] == 422
