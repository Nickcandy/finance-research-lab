"""Markdown backtest report with charts (reports/quant/<strategy>.md)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from .data.store import DEFAULT_DATA_DIR, read_raw_bars, reconcile
from .metrics import drawdown, format_metric
from .research import InstrumentStudy, study_instrument
from .strategies import get_strategy
from .universe import Universe

DEFAULT_REPORT_DIR = Path("reports/quant")
CJK_FONTS = ["PingFang SC", "Hiragino Sans GB", "Heiti SC", "Songti SC", "Arial Unicode MS", "DejaVu Sans"]


def _pct(v: float | None) -> str:
    return "—" if v is None else f"{v:.1%}"


def _num(v: float | None) -> str:
    return "—" if v is None else f"{v:.2f}"


def _plt():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams["font.sans-serif"] = CJK_FONTS
    plt.rcParams["axes.unicode_minus"] = False
    return plt


def _slug(symbol: str) -> str:
    return symbol.replace("/", "-").replace(".", "_")


def plot_equity(study: InstrumentStudy, path: Path, split_date: str) -> None:
    plt = _plt()
    eq, bench = study.full.equity, study.full.benchmark_equity
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 5.5), sharex=True, height_ratios=[3, 1.3])
    ax1.plot(eq.index, eq / eq.iloc[0], label="策略", color="#1f6feb", lw=1.4)
    ax1.plot(bench.index, bench / bench.iloc[0], label="买入持有", color="#8b949e", lw=1.1)
    ax1.set_yscale("log")
    ax1.set_ylabel("净值（对数）")
    ax1.legend(loc="upper left", frameon=False)
    ax1.set_title(f"{study.inst.label} · {get_strategy(study.strategy).label} {study.params}")
    ax2.fill_between(eq.index, drawdown(eq), 0, color="#1f6feb", alpha=0.35, label="策略回撤")
    ax2.plot(bench.index, drawdown(bench), color="#8b949e", lw=0.9, label="买入持有回撤")
    ax2.set_ylabel("回撤")
    ax2.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    split = pd.Timestamp(split_date)
    if eq.index[0] < split < eq.index[-1]:
        for ax in (ax1, ax2):
            ax.axvline(split, color="#d29922", ls="--", lw=1)
        ax1.text(split, ax1.get_ylim()[1], " 样本外 →", va="top", color="#d29922", fontsize=9)
    for ax in (ax1, ax2):
        ax.grid(alpha=0.25)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)


def plot_sensitivity(study: InstrumentStudy, path: Path) -> None:
    plt = _plt()
    sweep = study.sweep
    fig, ax = plt.subplots(figsize=(9, 3.6))
    if study.strategy == "ma":
        for col, label, color in [
            ("is_sharpe", "样本内", "#1f6feb"),
            ("oos_sharpe", "样本外", "#d29922"),
            ("full_sharpe", "全区间", "#57606a"),
        ]:
            if col in sweep:
                ax.plot(sweep["window"], sweep[col], marker="o", ms=3, label=f"策略 · {label}", color=color)
                bench = sweep[col.replace("_sharpe", "_bench_sharpe")].iloc[0]
                ax.axhline(bench, color=color, ls=":", lw=1, label=f"买入持有 · {label}")
        ax.axvline(study.params["window"], color="#cf222e", lw=0.8)
        ax.set_xlabel("均线天数")
        ax.set_ylabel("夏普比率")
        ax.legend(frameon=False, fontsize=8, ncol=3)
        ax.grid(alpha=0.25)
    else:
        col = "oos_sharpe" if "oos_sharpe" in sweep else "full_sharpe"
        table = sweep.pivot(index="exit", columns="entry", values=col).sort_index(ascending=False)
        from matplotlib.colors import TwoSlopeNorm

        bench = float(sweep[col.replace("_sharpe", "_bench_sharpe")].iloc[0])
        values = table.to_numpy()
        lo, hi = float(pd.Series(values.ravel()).min()), float(pd.Series(values.ravel()).max())
        norm = TwoSlopeNorm(vcenter=bench, vmin=min(lo, bench - 1e-3), vmax=max(hi, bench + 1e-3))
        im = ax.imshow(values, cmap="RdYlGn", aspect="auto", norm=norm)
        ax.set_xticks(range(len(table.columns)), table.columns)
        ax.set_yticks(range(len(table.index)), table.index)
        ax.set_xlabel("入场：创 N 日新高")
        ax.set_ylabel("离场：跌破 M 日新低")
        for (i, j), v in pd.DataFrame(values).stack().items():
            if pd.notna(v):  # exit >= entry combinations are not run
                ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=7)
        bar = fig.colorbar(im, ax=ax, label=f"夏普（{'样本外' if col == 'oos_sharpe' else '全区间'}）")
        bar.ax.axhline(bench, color="black", lw=1)
        ax.set_title(f"绿色 = 跑赢买入持有（夏普 {bench:.2f}），红色 = 跑输", fontsize=9)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)


def _beats_share(sweep: pd.DataFrame, prefix: str) -> float | None:
    col = f"{prefix}_sharpe"
    if col not in sweep:
        return None
    return float((sweep[col] > sweep[f"{prefix}_bench_sharpe"]).mean())


def write_report(
    universe: Universe,
    strategy: str,
    *,
    symbols: list[str] | None = None,
    params: dict | None = None,
    data_dir: str | Path = DEFAULT_DATA_DIR,
    report_dir: str | Path = DEFAULT_REPORT_DIR,
) -> Path:
    spec = get_strategy(strategy)
    report_dir = Path(report_dir)
    img_dir = report_dir / "img"
    insts = [universe.get(s) for s in symbols] if symbols else list(universe.instruments)
    studies = [study_instrument(universe, inst, strategy, params, data_dir=data_dir) for inst in insts]
    merged = {**spec.defaults, **(params or {})}

    lines = [
        f"# 回测报告：{spec.label}",
        "",
        f"> 生成日期：{date.today().isoformat()}　参数：`{merged}`　样本外起点：{universe.split_date}",
        "> 由 `finance-lab quant report` 自动生成，数字全部来自本地数据和代码，没有人工挑选。",
        "",
        "## 规则",
        "",
        "- **信号**：第 t 天收盘后计算；**第 t+1 天开盘价成交**，避免用到当天还拿不到的价格。",
        "- **仓位**：只做多，满仓或空仓，空仓时现金不计利息。",
        "- **成本**（单边）：" + "；".join(
            f"{kind} 手续费 {c.fee:.3%}、滑点 {c.slippage:.2%}" for kind, c in universe.costs.items()
        ) + "。",
        "- **价格**：A 股用后复权价格（ETF 的复权因子已用跟踪指数校验，见文末）；加密货币用 Binance 现货日线（UTC 0 点切分）。",
        "- **基准**：同一标的、同一区间、同样成本的买入持有。",
        "- **校验**：每个标的都用一段独立写的逐日循环重算一遍净值，和 vectorbt 的结果对比（下表“对账误差”）。",
        f"- **样本内外**：{universe.split_date} 之前是样本内，之后是样本外。参数网格在两段上分别跑，样本外只用来检验，不用来挑参数。",
        "",
        "## 总览",
        "",
        "| 标的 | 区间 | 年化（策略 / 持有） | 夏普（策略 / 持有） | 最大回撤（策略 / 持有） | 样本外夏普（策略 / 持有） | 参数网格中样本外跑赢持有的比例 | 对账误差 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for s in studies:
        m, b = s.full.metrics, s.full.benchmark_metrics
        oos = s.out_of_sample
        oos_cell = f"{_num(oos.metrics.sharpe)} / {_num(oos.benchmark_metrics.sharpe)}" if oos else "—"
        lines.append(
            f"| {s.inst.label} | {m.start} – {m.end} | {_pct(m.cagr)} / {_pct(b.cagr)} | "
            f"{_num(m.sharpe)} / {_num(b.sharpe)} | {_pct(m.max_drawdown)} / {_pct(b.max_drawdown)} | "
            f"{oos_cell} | {_pct(_beats_share(s.sweep, 'oos'))} | {s.reference_gap:.0e} |"
        )

    wins_full = sum(s.full.metrics.sharpe > s.full.benchmark_metrics.sharpe for s in studies)
    oos_studies = [s for s in studies if s.out_of_sample]
    wins_oos = sum(s.out_of_sample.metrics.sharpe > s.out_of_sample.benchmark_metrics.sharpe for s in oos_studies)
    dd_better = sum(s.full.metrics.max_drawdown > s.full.benchmark_metrics.max_drawdown for s in studies)
    lines += [
        "",
        "**汇总**：",
        f"- 全区间夏普跑赢买入持有：{wins_full} / {len(studies)} 个标的。",
        f"- 样本外夏普跑赢买入持有：{wins_oos} / {len(oos_studies)} 个标的。",
        f"- 最大回撤比买入持有小：{dd_better} / {len(studies)} 个标的。",
        "",
        "## 逐个标的",
        "",
    ]
    for s in studies:
        slug = _slug(s.inst.symbol)
        eq_img = img_dir / f"{strategy}-{slug}-equity.png"
        sens_img = img_dir / f"{strategy}-{slug}-sensitivity.png"
        plot_equity(s, eq_img, universe.split_date)
        plot_sensitivity(s, sens_img)
        rows = [("全区间", s.full), ("样本内", s.in_sample), ("样本外", s.out_of_sample)]
        lines += [
            f"### {s.inst.label}",
            "",
            f"![净值与回撤](img/{eq_img.name})",
            "",
            "| 区间 | 开始 | 结束 | 年化 | 年化波动 | 夏普 | 最大回撤 | 卡玛 | 持仓时间 | 每年交易 | 持有：年化 / 夏普 / 最大回撤 |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for name, r in rows:
            if r is None:
                lines.append(f"| {name} | 数据不足一年 | | | | | | | | | |")
                continue
            m, b = r.metrics.as_dict(), r.benchmark_metrics
            cells = [format_metric(k, m[k]) for k in ["start", "end", "cagr", "ann_vol", "sharpe", "max_drawdown", "calmar", "exposure", "trades_per_year"]]
            lines.append(
                f"| {name} | " + " | ".join(cells)
                + f" | {_pct(b.cagr)} / {_num(b.sharpe)} / {_pct(b.max_drawdown)} |"
            )
        trades = s.full.trades
        closed = trades[trades["status"] == "Closed"]
        if len(closed):
            wins = closed.loc[closed["return"] > 0, "return"].mean()
            losses = closed.loc[closed["return"] <= 0, "return"].mean()
            summary = (
                f"交易 {len(trades)} 笔，胜率 {(closed['return'] > 0).mean():.0%}，"
                f"平均盈利 {_pct(wins)}，平均亏损 {_pct(losses)}。"
            )
            lines += ["", summary]
        lines += ["", f"![参数敏感性](img/{sens_img.name})", ""]

    lines += ["## 数据校验", ""]
    any_repair = False
    for inst in insts:
        if not inst.tracks:
            continue
        _, repairs = reconcile(read_raw_bars(inst.symbol, data_dir), read_raw_bars(inst.tracks, data_dir))
        for r in repairs:
            any_repair = True
            lines.append(f"- {inst.label} 对照 {inst.tracks}：{r.describe()}")
    if not any_repair:
        lines.append("- 跟踪指数校验没有发现需要修复的复权因子。")
    lines += [
        "",
        "## 局限",
        "",
        "- 指数本身不能交易，指数的结果只用来看长周期规律；能交易的是对应的 ETF。",
        "- 空仓期现金按 0 收益计算，实际可以买货币基金，策略结果偏保守。",
        "- 免费数据源（BaoStock、Binance 公开行情）只用于个人研究。",
        "- 过去的结果不代表未来，这份报告不构成投资建议。",
        "",
    ]
    report_dir.mkdir(parents=True, exist_ok=True)
    path = report_dir / f"{strategy}.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
