"""Quant dashboard: `streamlit run apps/quant_dashboard.py` (from the repo root).

Read-only: it reads local bars and the paper-trading ledger; it never downloads data or
places orders. Refresh data with `finance-lab quant data update` / `quant paper run`.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from finance_research_lab.quant.data.store import load_instrument
from finance_research_lab.quant.metrics import METRIC_LABELS, drawdown, format_metric
from finance_research_lab.quant.paper import DEFAULT_DB, load_ledger, nav_history, signal_detail
from finance_research_lab.quant.research import backtest_instrument, sweep
from finance_research_lab.quant.strategies import STRATEGIES
from finance_research_lab.quant.universe import load_universe

st.set_page_config(page_title="量化工作台", layout="wide")
BLUE, GREY, AMBER = "#1f6feb", "#8b949e", "#d29922"


@st.cache_data(show_spinner=False)
def universe():
    return load_universe()


@st.cache_data(show_spinner=False)
def bars(symbol: str) -> pd.DataFrame:
    u = universe()
    return load_instrument(u.get(symbol))


@st.cache_data(show_spinner="跑参数网格…")
def sweep_table(symbol: str, strategy: str) -> pd.DataFrame:
    u = universe()
    return sweep(u, u.get(symbol), strategy, bars=bars(symbol))


u = universe()
st.title("中长期量化工作台")
st.caption(
    f"数据：本地 Parquet（BaoStock / Binance）　样本外起点：{u.split_date}　"
    "只读页面：更新数据请运行 `finance-lab quant data update`，模拟盘请运行 `finance-lab quant paper run`。"
)

# --- 1. current signals -----------------------------------------------------------------
st.header("① 当前信号")
spec = STRATEGIES[u.paper.strategy]
params = {**spec.defaults, **u.paper.params}
rows = []
for inst in u.instruments:
    try:
        b = bars(inst.symbol)
    except FileNotFoundError:
        continue
    target = spec.signal(b["close"], **params)
    changes = target[target != target.shift()].index
    detail = signal_detail(spec.name, b["close"], params)
    rows.append(
        {
            "标的": inst.label,
            "最新数据": b.index[-1].strftime("%Y-%m-%d"),
            "信号": "持有" if target.iloc[-1] else "空仓",
            "距离触发线": detail.get("distance", detail.get("to_upper")),
            "上次变化": changes[-1].strftime("%Y-%m-%d") if len(changes) > 1 else "—",
            "模拟盘": "✓" if inst.paper else "",
        }
    )
signals = pd.DataFrame(rows)
st.caption(f"策略：{spec.label} {params}。“距离触发线”= 收盘价相对均线的偏离（均线策略）。")
st.dataframe(
    signals.style.format({"距离触发线": "{:+.1%}"}).map(
        lambda v: "color: #1a7f37; font-weight: 600" if v == "持有" else "color: #cf222e", subset=["信号"]
    ),
    hide_index=True,
    use_container_width=True,
)

# --- 2. backtest ------------------------------------------------------------------------
st.header("② 回测")
c1, c2, c3 = st.columns([2, 1, 2])
labels = {i.label: i.symbol for i in u.instruments}
symbol = labels[c1.selectbox("标的", list(labels), index=0)]
strategy = c2.selectbox("策略", list(STRATEGIES), format_func=lambda k: STRATEGIES[k].label)
s_spec = STRATEGIES[strategy]
chosen = {}
with c3:
    for key, default in s_spec.defaults.items():
        grid = s_spec.grid[key]
        chosen[key] = st.slider(key, min(grid), max(grid), default, step=grid[1] - grid[0])
if strategy == "donchian" and chosen["exit"] >= chosen["entry"]:
    st.warning("离场天数要小于入场天数。")
    st.stop()

inst = u.get(symbol)
result = backtest_instrument(u, inst, strategy, chosen, bars=bars(symbol))
fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.7, 0.3], vertical_spacing=0.04)
eq, bench = result.equity, result.benchmark_equity
fig.add_trace(go.Scatter(x=eq.index, y=eq / eq.iloc[0], name="策略", line={"color": BLUE}), 1, 1)
fig.add_trace(go.Scatter(x=bench.index, y=bench / bench.iloc[0], name="买入持有", line={"color": GREY}), 1, 1)
fig.add_trace(go.Scatter(x=eq.index, y=drawdown(eq), name="策略回撤", fill="tozeroy", line={"color": BLUE, "width": 0.5}), 2, 1)
fig.add_trace(go.Scatter(x=bench.index, y=drawdown(bench), name="持有回撤", line={"color": GREY, "width": 0.8}), 2, 1)
fig.add_vline(x=pd.Timestamp(u.split_date), line={"color": AMBER, "dash": "dash"})
fig.update_yaxes(type="log", title="净值（对数）", row=1, col=1)
fig.update_yaxes(tickformat=".0%", title="回撤", row=2, col=1)
fig.update_layout(height=520, margin={"t": 20, "b": 10}, legend={"orientation": "h", "y": 1.04})
st.plotly_chart(fig, use_container_width=True)

m, b = result.metrics.as_dict(), result.benchmark_metrics.as_dict()
st.dataframe(
    pd.DataFrame(
        {
            "策略": {label: format_metric(k, m[k]) for k, label in METRIC_LABELS.items()},
            "买入持有": {label: format_metric(k, b[k]) for k, label in METRIC_LABELS.items()},
        }
    ).T,
    use_container_width=True,
)
with st.expander(f"全部 {len(result.trades)} 笔交易"):
    st.dataframe(result.trades, use_container_width=True)

# --- 3. sensitivity ---------------------------------------------------------------------
st.header("③ 参数敏感性")
st.caption("看一整片区域，不挑最好的那个点。只有一个点好看、旁边都差，说明是巧合。")
table = sweep_table(symbol, strategy)
window = "oos" if "oos_sharpe" in table else "full"
bench_sharpe = float(table[f"{window}_bench_sharpe"].iloc[0])
if strategy == "ma":
    sfig = go.Figure()
    for col, name, color in [("is_sharpe", "样本内", BLUE), ("oos_sharpe", "样本外", AMBER), ("full_sharpe", "全区间", GREY)]:
        if col in table:
            sfig.add_trace(go.Scatter(x=table["window"], y=table[col], mode="lines+markers", name=f"策略 · {name}", line={"color": color}))
            sfig.add_hline(y=float(table[col.replace("_sharpe", "_bench_sharpe")].iloc[0]), line={"color": color, "dash": "dot"})
    sfig.update_layout(height=340, xaxis_title="均线天数", yaxis_title="夏普（虚线 = 买入持有）", margin={"t": 20})
else:
    pivot = table.pivot(index="exit", columns="entry", values=f"{window}_sharpe")
    sfig = go.Figure(
        go.Heatmap(
            z=pivot.to_numpy(), x=[str(c) for c in pivot.columns], y=[str(i) for i in pivot.index],
            colorscale="RdYlGn", zmid=bench_sharpe, texttemplate="%{text}",
            text=pivot.round(2).astype(object).where(pivot.notna(), "").to_numpy(),
            colorbar={"title": "夏普"},
        )
    )
    sfig.update_layout(
        height=380, xaxis_title="入场：创 N 日新高", yaxis_title="离场：跌破 M 日新低", margin={"t": 30},
        xaxis_type="category", yaxis_type="category",
        title={"text": f"{'样本外' if window == 'oos' else '全区间'}夏普；绿色 = 跑赢买入持有（{bench_sharpe:.2f}）", "font": {"size": 13}},
    )
st.plotly_chart(sfig, use_container_width=True)

# --- 4. paper trading -------------------------------------------------------------------
st.header("④ 模拟盘")
ledger = load_ledger(DEFAULT_DB)
if ledger["nav"].empty:
    st.info("还没有模拟盘记录。运行 `finance-lab quant paper run` 开始。")
else:
    nav = nav_history(DEFAULT_DB)
    init = float(ledger["sleeves"]["init_cash"].sum())
    last = float(nav["total"].iloc[-1])
    k1, k2, k3 = st.columns(3)
    k1.metric("当前净值", f"{last:,.0f}", f"{last / init - 1:+.2%}")
    k2.metric("运行次数", len(nav))
    k3.metric("成交笔数", len(ledger["fills"]))
    if len(nav) > 1:
        nfig = go.Figure(go.Scatter(x=pd.to_datetime(nav.index), y=nav["total"], mode="lines+markers", line={"color": BLUE}))
        nfig.update_layout(height=300, yaxis_title="纸面净值", margin={"t": 20})
        st.plotly_chart(nfig, use_container_width=True)
    else:
        st.caption("净值曲线要等第二次运行后才会出现。")
    st.subheader("各标的")
    st.dataframe(nav.drop(columns="total").iloc[::-1].round(0), use_container_width=True)
    st.subheader("成交记录")
    st.dataframe(ledger["fills"].iloc[::-1], hide_index=True, use_container_width=True)
