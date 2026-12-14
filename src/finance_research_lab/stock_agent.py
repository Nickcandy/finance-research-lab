"""Stock research agent: the model decides which data tools to call, in a loop, until done.

Unlike the daily-radar workflow (fixed steps, LLM fills JSON), here the LLM plans:

    question -> [model picks a tool -> code runs it -> result goes back] x N -> answer

Guardrails: a hard cap on model turns and tool calls, truncated tool outputs (context
budget), every LLM call recorded in the usage ledger, and a system prompt that requires
answers to rest on tool results and forbids buy/sell instructions.
"""

from __future__ import annotations

import json
import logging
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Protocol

from .agents.tools import ToolRegistry, ToolSpec
from .timeutil import atomic_write_json, read_json_or_none, shanghai_now

logger = logging.getLogger(__name__)

MAX_TURNS = 8
MAX_TOOL_CALLS = 16
MAX_TOOL_OUTPUT_CHARS = 6000
MAX_QUESTION_CHARS = 500

SYSTEM_PROMPT = """你是一名 A 股个股研究助理，帮助用户做研究，而不是替用户做交易决定。

工作方式：
1. 先用工具获取事实，再下结论。所有数字（价格、涨跌幅、财务数据、胜率）必须来自工具结果，不得编造。
2. 用户只给了公司名时，先用 resolve_stock 找到代码。
3. 按问题需要选择工具，不必每个都调用；信息足够时就停止调用并作答。
4. 工具失败或数据缺失时，在回答里明确说明缺了什么。

回答要求（中文，Markdown）：
## 结论摘要 —— 3 句话以内
## 事实与证据 —— 每条注明来源（工具名、日期或链接）
## 技术面 —— 趋势、支撑/压力、参考止损；涉及胜率时必须同时写出样本数
## 风险与待验证 —— 可能推翻结论的因素
## 数据局限

边界：不给出"买入/卖出/加仓/清仓"等指令或仓位建议；技术面价位和历史胜率只是参考，
要明确区分"事实"和"推断"。"""


class ToolCallingClient(Protocol):
    def tool_completion(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float = ...,
        timeout: int | None = ...,
        scope_id: str = ...,
        tool_choice: str = ...,
        operation: str = ...,
    ) -> Any: ...


ProgressCallback = Callable[[dict[str, Any]], None]


@dataclass(frozen=True)
class AgentResult:
    status: str
    answer: str
    steps: list[dict[str, Any]]
    turns: int
    tool_calls: int
    error: str = ""


def run_stock_agent(
    question: str,
    *,
    client: ToolCallingClient,
    registry: ToolRegistry,
    symbol: str | None = None,
    on_step: ProgressCallback | None = None,
    max_turns: int = MAX_TURNS,
    max_tool_calls: int = MAX_TOOL_CALLS,
    scope_id: str = "",
) -> AgentResult:
    question = question.strip()[:MAX_QUESTION_CHARS]
    context = f"\n（用户当前正在查看股票 {symbol}）" if symbol else ""
    today = shanghai_now().strftime("%Y-%m-%d %A")
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": f"{SYSTEM_PROMPT}\n\n今天是 {today}（北京时间）。"},
        {"role": "user", "content": question + context},
    ]
    tools = registry.to_openai_tools()
    steps: list[dict[str, Any]] = []
    tool_calls_used = 0

    def record(step: dict[str, Any]) -> None:
        steps.append(step)
        if on_step is not None:
            on_step(step)

    for turn in range(1, max_turns + 1):
        budget_left = max_tool_calls - tool_calls_used
        final_turn = turn == max_turns or budget_left <= 0
        if final_turn:
            messages.append(
                {
                    "role": "user",
                    "content": "工具调用次数已用完。请仅基于以上已获得的信息给出最终回答，不要再调用工具。",
                }
            )
        response = client.tool_completion(
            messages=messages,
            tools=tools,
            scope_id=scope_id,
            tool_choice="none" if final_turn else "auto",
            operation="stock_agent",
        )
        message = response.raw if isinstance(response.raw, dict) else {}
        calls = message.get("tool_calls") or []
        if final_turn or not calls:
            answer = (response.content or "").strip()
            record({"type": "answer", "turn": turn})
            return AgentResult("succeeded", answer, steps, turn, tool_calls_used)

        assistant: dict[str, Any] = {
            "role": "assistant",
            "content": message.get("content") or "",
            "tool_calls": calls,
        }
        # DeepSeek thinking models require their reasoning to be sent back with tool calls.
        if message.get("reasoning_content"):
            assistant["reasoning_content"] = message["reasoning_content"]
        messages.append(assistant)
        if message.get("content"):
            record({"type": "thought", "turn": turn, "text": str(message["content"])[:500]})

        for call in calls:
            call_id = str(call.get("id", ""))
            function = call.get("function") or {}
            name = str(function.get("name", ""))
            if tool_calls_used >= max_tool_calls:
                output = {"error": "tool call budget exhausted"}
                status = "skipped"
                arguments: dict[str, Any] = {}
                elapsed = 0.0
            else:
                tool_calls_used += 1
                arguments, output, status, elapsed = _execute(registry, name, function)
            text = _tool_text(output)
            messages.append({"role": "tool", "tool_call_id": call_id, "content": text})
            record(
                {
                    "type": "tool",
                    "turn": turn,
                    "name": name,
                    "arguments": arguments,
                    "status": status,
                    "summary": _summary(name, output, status),
                    "elapsed_ms": round(elapsed * 1000),
                }
            )
    return AgentResult("failed", "", steps, max_turns, tool_calls_used, "turn limit reached")


def _execute(
    registry: ToolRegistry, name: str, function: dict[str, Any]
) -> tuple[dict[str, Any], Any, str, float]:
    started = time.monotonic()
    try:
        arguments = json.loads(function.get("arguments") or "{}")
        if not isinstance(arguments, dict):
            raise ValueError("arguments must be a JSON object")
    except ValueError as exc:
        return {}, {"error": f"invalid arguments: {exc}"}, "error", 0.0
    try:
        result = registry.execute(name, arguments)
    except KeyError:
        return arguments, {"error": f"unknown tool {name}"}, "error", 0.0
    except TypeError as exc:  # wrong/missing parameters
        return arguments, {"error": f"bad parameters: {exc}"}, "error", 0.0
    elapsed = time.monotonic() - started
    if result.status != "success":
        return arguments, {"error": result.error}, "error", elapsed
    return arguments, result.output, "success", elapsed


def _tool_text(output: Any) -> str:
    text = json.dumps(output, ensure_ascii=False, default=str)
    if len(text) > MAX_TOOL_OUTPUT_CHARS:
        text = text[:MAX_TOOL_OUTPUT_CHARS] + "…（结果过长已截断）"
    return text


def _summary(name: str, output: Any, status: str) -> str:
    if status != "success":
        return str(output.get("error", "失败")) if isinstance(output, dict) else "失败"
    if isinstance(output, dict):
        if "summary" in output:
            return str(output["summary"])
        if "items" in output and isinstance(output["items"], list):
            return f"{len(output['items'])} 条结果"
    if isinstance(output, list):
        return f"{len(output)} 条结果"
    return "完成"


# ---- run storage and background service -------------------------------------------


class AgentRunStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def create(self, question: str, symbol: str | None) -> dict[str, Any]:
        now = shanghai_now()
        run_id = f"{now.strftime('%Y%m%dT%H%M%S')}-{secrets.token_hex(3)}"
        payload = {
            "id": run_id,
            "question": question,
            "symbol": symbol or "",
            "status": "queued",
            "created_at": now.isoformat(timespec="seconds"),
            "updated_at": now.isoformat(timespec="seconds"),
            "steps": [],
            "answer": "",
            "error": "",
            "usage": None,
        }
        self.save(payload)
        return payload

    def save(self, payload: dict[str, Any]) -> None:
        payload["updated_at"] = shanghai_now().isoformat(timespec="seconds")
        atomic_write_json(self.path(payload["id"]), payload)

    def get(self, run_id: str) -> dict[str, Any] | None:
        if not _valid_run_id(run_id):
            return None
        payload = read_json_or_none(self.path(run_id))
        return payload if isinstance(payload, dict) else None

    def list(self, *, symbol: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        if not self.root.is_dir():
            return []
        out = []
        for path in sorted(self.root.glob("*.json"), reverse=True):
            payload = read_json_or_none(path)
            if not isinstance(payload, dict):
                continue
            if symbol and payload.get("symbol") != symbol:
                continue
            out.append(
                {key: payload.get(key) for key in ("id", "question", "symbol", "status", "created_at")}
            )
            if len(out) >= limit:
                break
        return out

    def path(self, run_id: str) -> Path:
        return self.root / f"{run_id}.json"


def _valid_run_id(run_id: str) -> bool:
    parts = run_id.split("-")
    return (
        len(parts) == 2
        and len(parts[0]) == 15
        and parts[0][8] == "T"
        and parts[0].replace("T", "").isdigit()
        and all(c in "0123456789abcdef" for c in parts[1])
    )


# ---- tools ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AgentDataConfig:
    a_share_universe_path: str | Path
    watchlist_path: str | Path
    snapshot_path: str | Path
    event_cache_path: str | Path = "data/event_cache/ths"
    evidence_cache_path: str | Path = "data/akshare_cache"
    price_cache_path: str | Path = "data/price_cache"


def build_stock_tools(config: AgentDataConfig) -> ToolRegistry:
    from .watchlist_store import WatchlistStore

    store = WatchlistStore(config.watchlist_path, config.a_share_universe_path)
    registry = ToolRegistry()

    def symbol_param(description: str = "A 股代码，如 300308.SZ") -> dict[str, Any]:
        return {"type": "string", "description": description}

    def resolve_stock(query: str) -> dict[str, Any]:
        matches = store.search(query, limit=5)
        return {
            "summary": "、".join(f"{c.name}({c.symbol})" for c in matches) or "未找到",
            "items": [
                {"symbol": c.symbol, "name": c.name, "industry": c.industry, "themes": list(c.themes)}
                for c in matches
            ],
        }

    def company_profile(symbol: str) -> dict[str, Any]:
        from .price_history import normalize_symbol

        code = normalize_symbol(symbol)
        company = next((c for c in store._universe() if c.symbol == code), None)
        if company is None:
            return {"summary": "公司库中没有该代码", "symbol": code}
        return {
            "summary": f"{company.name}，{company.industry or '行业未知'}",
            "symbol": company.symbol,
            "name": company.name,
            "industry": company.industry,
            "themes": list(company.themes),
            "business_summary": company.business_summary[:1500],
        }

    def technical(symbol: str) -> dict[str, Any]:
        from .price_history import load_daily_bars, normalize_symbol
        from .technical_analysis import analyze

        code = normalize_symbol(symbol)
        result = analyze(code, load_daily_bars(code, 1000, cache_dir=config.price_cache_path))
        result.pop("chart", None)
        trend = result["trend"]["label"]
        result["summary"] = f"收盘 {result['close']}，{trend}，技术信号{result['bias']['label']}"
        return result

    def announcements(symbol: str, days: int = 30) -> dict[str, Any]:
        from datetime import timedelta

        from .akshare_evidence import AkShareEvidenceProvider
        from .price_history import normalize_symbol
        from .timeutil import shanghai_today

        days = max(1, min(int(days), 90))
        today = shanghai_today()
        provider = AkShareEvidenceProvider(config.evidence_cache_path)
        rows = provider.announcements(
            normalize_symbol(symbol),
            (today - timedelta(days=days)).isoformat(),
            today.isoformat(),
        )
        items = [
            {"date": a.published_at, "title": a.title, "type": a.announcement_type, "url": a.url}
            for a in rows[:30]
        ]
        return {"summary": f"近 {days} 天 {len(rows)} 条公告", "items": items}

    def financials(symbol: str) -> dict[str, Any]:
        from dataclasses import asdict

        from .akshare_evidence import AkShareEvidenceProvider
        from .price_history import normalize_symbol

        rows = AkShareEvidenceProvider(config.evidence_cache_path).financials(normalize_symbol(symbol))
        items = [
            {k: v for k, v in asdict(row).items() if k not in ("provider", "source_url", "fetched_at")}
            for row in rows
        ]
        return {
            "summary": f"{len(items)} 期财报（营收、净利润为年内累计值）",
            "items": items,
        }

    def search_news(keyword: str, days: int = 7) -> dict[str, Any]:
        items = _search_cached_news(Path(config.event_cache_path), keyword, max(1, min(int(days), 30)))
        return {"summary": f"{len(items)} 条相关快讯", "items": items[:20]}

    def radar_view(symbol: str) -> dict[str, Any]:
        from .price_history import normalize_symbol

        return _radar_view(Path(config.snapshot_path), normalize_symbol(symbol))

    def watchlist() -> dict[str, Any]:
        items = store.list()
        return {
            "summary": f"观察池 {len(items)} 只",
            "items": [
                {"symbol": i.symbol, "name": i.name, "thesis": i.thesis, "risks": i.risks}
                for i in items
            ],
        }

    specs = [
        ToolSpec(
            "resolve_stock",
            "按名称或代码模糊查找 A 股，返回代码。用户只给公司名时先调用它。",
            {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
            resolve_stock,
        ),
        ToolSpec(
            "get_company_profile",
            "公司行业、主题和主营业务简介。",
            {"type": "object", "properties": {"symbol": symbol_param()}, "required": ["symbol"]},
            company_profile,
        ),
        ToolSpec(
            "get_technical_analysis",
            "日线技术面：均线/MACD/RSI/布林/ATR、趋势、多空信号、支撑压力位、参考止损、"
            "以及本股历史上相似技术状态之后的涨跌统计与样本数。",
            {"type": "object", "properties": {"symbol": symbol_param()}, "required": ["symbol"]},
            technical,
        ),
        ToolSpec(
            "get_announcements",
            "巨潮资讯公司公告列表（标题、类型、日期、链接）。",
            {
                "type": "object",
                "properties": {
                    "symbol": symbol_param(),
                    "days": {"type": "integer", "description": "回看天数，1-90，默认 30"},
                },
                "required": ["symbol"],
            },
            announcements,
        ),
        ToolSpec(
            "get_financials",
            "最近 4 期财务指标：营收、净利润及同比、毛利率、经营现金流。",
            {"type": "object", "properties": {"symbol": symbol_param()}, "required": ["symbol"]},
            financials,
        ),
        ToolSpec(
            "search_news",
            "在本地缓存的同花顺 7x24 快讯中按关键词搜索（公司名、行业、主题词）。",
            {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string"},
                    "days": {"type": "integer", "description": "回看天数，1-30，默认 7"},
                },
                "required": ["keyword"],
            },
            search_news,
        ),
        ToolSpec(
            "get_radar_view",
            "最新事件雷达对该股的判断：相关事件、影响方向与分数、观察池预警。",
            {"type": "object", "properties": {"symbol": symbol_param()}, "required": ["symbol"]},
            radar_view,
        ),
        ToolSpec(
            "get_watchlist",
            "用户观察池中的股票及其关注逻辑和已知风险。",
            {"type": "object", "properties": {}},
            watchlist,
        ),
    ]
    for spec in specs:
        registry.register(spec)
    return registry


def _search_cached_news(cache_dir: Path, keyword: str, days: int) -> list[dict[str, Any]]:
    keyword = keyword.strip()
    if not keyword or not cache_dir.is_dir():
        return []
    files = sorted(cache_dir.glob("????-??-??.json"), reverse=True)[: days + 1]
    seen: set[str] = set()
    found: list[dict[str, Any]] = []
    for path in files:
        payload = read_json_or_none(path)
        if not isinstance(payload, dict):
            continue
        for row in payload.get("items", []):
            if not isinstance(row, dict):
                continue
            text = f"{row.get('headline', '')}{row.get('body', '')}"
            key = row.get("url") or row.get("headline", "")
            if keyword in text and key not in seen:
                seen.add(key)
                found.append(
                    {
                        "time": row.get("published_at", ""),
                        "headline": row.get("headline", ""),
                        "body": str(row.get("body", ""))[:300],
                        "url": row.get("url", ""),
                    }
                )
    found.sort(key=lambda item: item["time"], reverse=True)
    return found


def _radar_view(snapshot_path: Path, symbol: str) -> dict[str, Any]:
    payload = read_json_or_none(snapshot_path)
    if not isinstance(payload, dict):
        return {"summary": "暂无事件雷达日报"}
    impacts = []
    for event in payload.get("events", []):
        for candidate in event.get("candidates", []):
            if candidate.get("symbol") == symbol:
                impacts.append(
                    {
                        "event": event.get("title"),
                        "direction": candidate.get("impact_direction"),
                        "score": candidate.get("impact_score"),
                        "type": candidate.get("impact_type"),
                        "verification": candidate.get("verification_status"),
                        "reasoning": str(candidate.get("reasoning", ""))[:300],
                        "risks": candidate.get("risks", [])[:3],
                    }
                )
    mentions = [
        {"event": event.get("title"), "time": event.get("latest_published_at"),
         "relation": stock.get("relation_type")}
        for event in payload.get("all_events", [])
        for stock in event.get("related_stocks", []) or []
        if stock.get("symbol") == symbol
    ]
    alerts = [
        {"event": a.get("event_title"), "severity": a.get("severity"), "reasoning": a.get("reasoning")}
        for a in payload.get("alerts", [])
        if a.get("symbol") == symbol
    ]
    run = payload.get("run", {})
    return {
        "summary": f"雷达中 {len(impacts)} 条影响、{len(mentions)} 次提及、{len(alerts)} 条预警",
        "radar_window": f"{run.get('window_start', '')} ~ {run.get('window_end', '')}",
        "impacts": impacts,
        "mentions": mentions[:15],
        "alerts": alerts,
    }
