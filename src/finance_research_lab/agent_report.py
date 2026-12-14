from __future__ import annotations

from datetime import date

from .agent_models import AgentStep
from .timeutil import shanghai_today
from .models import (
    CompanyAnnouncement,
    Evidence,
    EvidencePlan,
    FinancialSnapshot,
    MarketSnapshot,
    ResearchAgentResult,
    ResearchTask,
    ValueChainScore,
)
from .report import render_research_report


def render_research_agent_report(
    result: ResearchAgentResult,
    steps: list[AgentStep],
    report_date: date | None = None,
) -> str:
    report_date = report_date or shanghai_today()
    return f"""# AI Research Agent 报告：{result.report.raw_news.headline}

> 生成日期：{report_date.isoformat()}
> 用途：研究辅助，不构成投资建议。

## Agent 执行摘要
{_format_steps(steps)}

## 研究任务
{_format_tasks(result.tasks)}

## Evidence-first 研究计划
{_format_evidence_first(result)}

## 证据列表
{_format_evidence(result.evidence)}

{render_research_report(result.report, report_date)}
"""


def _format_steps(steps: list[AgentStep]) -> str:
    if not steps:
        return "- 暂无"
    return "\n".join(
        f"- {step.step_name} via {step.tool_name}: {step.status}；{step.summary}"
        for step in steps
    )


def _format_tasks(tasks: tuple[ResearchTask, ...]) -> str:
    if not tasks:
        return "- 暂无"
    lines: list[str] = []
    for task in tasks:
        lines.extend(
            [
                f"- [ ] {task.question}",
                f"  - 理由：{task.rationale}",
                f"  - 需要：{task.data_needed}",
                f"  - 状态：{task.status}",
            ]
        )
    return "\n".join(lines)


def _format_evidence_first(result: ResearchAgentResult) -> str:
    sections = [
        "### 事件类型",
        _format_classification(result),
        "### 证据计划",
        _format_evidence_plan(result.evidence_plan),
        "### 支持证据",
        _format_supporting_evidence(
            result.company_announcements,
            result.financial_snapshots,
            result.market_snapshots,
        ),
        "### 反对证据",
        _format_counter_evidence(result.financial_snapshots, result.market_snapshots),
        "### 上下游 scale",
        _format_value_chain_scores(result.value_chain_scores),
        "### 市场反应",
        _format_market_snapshots(result.market_snapshots),
        "### 下一步验证",
        _format_next_questions(result.evidence_plan),
        "### 待补充",
        _format_evidence_warnings(result.evidence_warnings),
    ]
    return "\n".join(sections)


def _format_classification(result: ResearchAgentResult) -> str:
    if result.classification is None:
        return "- 待补充"
    classification = result.classification
    candidates = " / ".join(classification.candidate_symbols) or "待补充"
    return (
        f"- 类型：{classification.event_type}\n"
        f"- 候选标的：{candidates}\n"
        f"- 置信度：{classification.confidence}\n"
        f"- 理由：{classification.reasoning or '待补充'}"
    )


def _format_evidence_plan(plan: EvidencePlan | None) -> str:
    if plan is None:
        return "- 待补充"
    tools = " / ".join(plan.required_tools) or "待补充"
    questions = "\n".join(f"- [ ] {question}" for question in plan.questions) or "- [ ] 待补充"
    return f"- 需要工具：{tools}\n{questions}"


def _format_supporting_evidence(
    announcements: tuple[CompanyAnnouncement, ...],
    financials: tuple[FinancialSnapshot, ...],
    snapshots: tuple[MarketSnapshot, ...],
) -> str:
    lines: list[str] = []
    for announcement in announcements:
        lines.append(
            f"- 公告：{announcement.title}；日期：{announcement.published_at or '未提供'}；"
            f"来源：{announcement.provider or '未提供'}"
        )
    for financial in financials:
        lines.append(
            f"- 财报：{financial.symbol} {financial.report_period}；"
            f"收入：{_format_optional_number(financial.revenue)}；"
            f"净利润：{_format_optional_number(financial.net_profit)}；"
            f"经营现金流：{_format_optional_number(financial.operating_cash_flow)}"
        )
    for snapshot in snapshots:
        lines.append(
            f"- 行情：{snapshot.symbol} 最近 {snapshot.lookback_days} 日；"
            f"区间涨跌幅：{_format_optional_number(snapshot.period_return_pct)}%；"
            f"成交额：{snapshot.amount:g}"
        )
    if not lines:
        return "- 待补充"
    return "\n".join(lines)


def _format_value_chain_scores(scores: tuple[ValueChainScore, ...]) -> str:
    if not scores:
        return "- 待补充"
    lines: list[str] = []
    for score in scores:
        lines.append(
            f"- {score.symbol}：上游 {score.upstream_relevance_score} / "
            f"下游 {score.downstream_relevance_score} / "
            f"收入弹性 {score.revenue_elasticity_score}；{score.reasoning}"
        )
    return "\n".join(lines)


def _format_market_snapshots(snapshots: tuple[MarketSnapshot, ...]) -> str:
    if not snapshots:
        return "- 待补充"
    return "\n".join(
        f"- {snapshot.symbol}：{snapshot.trade_date} 收盘 {snapshot.close:g}，"
        f"当日涨跌幅 {snapshot.pct_chg:g}%，区间涨跌幅 "
        f"{_format_optional_number(snapshot.period_return_pct)}%，量比 "
        f"{_format_optional_number(snapshot.volume_ratio)}，成交额 {snapshot.amount:g}；"
        f"来源：{snapshot.provider or '未提供'}"
        for snapshot in snapshots
    )


def _format_counter_evidence(
    financials: tuple[FinancialSnapshot, ...], snapshots: tuple[MarketSnapshot, ...]
) -> str:
    lines: list[str] = []
    for financial in financials:
        if financial.revenue_yoy is not None and financial.revenue_yoy < 0:
            lines.append(f"- 财报：{financial.symbol} 营收同比为 {financial.revenue_yoy:g}%。")
        if financial.net_profit_yoy is not None and financial.net_profit_yoy < 0:
            lines.append(f"- 财报：{financial.symbol} 净利润同比为 {financial.net_profit_yoy:g}%。")
    for snapshot in snapshots:
        if snapshot.period_return_pct is not None and snapshot.period_return_pct < 0:
            lines.append(
                f"- 行情：{snapshot.symbol} 最近 {snapshot.lookback_days} 日下跌 "
                f"{snapshot.period_return_pct:g}%。"
            )
    return "\n".join(lines) if lines else "- 暂无明确反对证据；仍需结合公告正文和后续财报复核。"


def _format_evidence_warnings(warnings: tuple[str, ...]) -> str:
    if not warnings:
        return "- 暂无"
    return "\n".join(f"- {warning}" for warning in warnings)


def _format_next_questions(plan: EvidencePlan | None) -> str:
    if plan is None or not plan.questions:
        return "- [ ] 待补充"
    return "\n".join(f"- [ ] {question}" for question in plan.questions)


def _format_evidence(evidence: tuple[Evidence, ...]) -> str:
    if not evidence:
        return "- 暂无"
    lines: list[str] = []
    for item in evidence:
        supports = "；".join(item.supports) if item.supports else "待关联"
        lines.extend(
            [
                f"- {item.title}（{item.source_type}）",
                f"  - URL：{item.url or '未提供'}",
                f"  - 摘要：{item.summary}",
                f"  - 支持：{supports}",
            ]
        )
    return "\n".join(lines)


def _format_optional_number(value: float | None) -> str:
    if value is None:
        return "待补充"
    return f"{value:g}"
