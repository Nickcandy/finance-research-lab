import { useQuery } from "@tanstack/react-query";
import { AlertCircle, LineChart, RefreshCcw, TerminalSquare } from "lucide-react";
import { useState } from "react";
import { LoadingState } from "../components/PageState";
import { QuantEquityChart } from "../components/QuantEquityChart";
import { QuantSweepPanel } from "../components/QuantSweepPanel";
import {
  loadQuantBacktest,
  loadQuantOverview,
  loadQuantPaper,
  type QuantBacktest,
  type QuantInstrument,
  type QuantOverview,
  type QuantPaper,
  type QuantWindow,
} from "../data/quant";
import { KIND_LABELS, METRIC_ROWS, money, num, pct, WINDOW_LABELS } from "../utils/quantFormat";

function initialSymbol(overview: QuantOverview) {
  const requested = new URLSearchParams(window.location.search).get("symbol");
  const available = overview.instruments.filter((i) => i.available);
  return available.find((i) => i.symbol === requested)?.symbol ?? available[0]?.symbol ?? "";
}

/** Mid/long-term trend-following research: signals, backtests, sensitivity and the paper account. */
export function QuantPage() {
  const overview = useQuery({ queryKey: ["quant-overview"], queryFn: loadQuantOverview, retry: false });

  if (overview.isPending) return <LoadingState />;
  if (overview.isError) {
    return (
      <div className="mx-auto flex min-h-[60vh] max-w-xl items-center px-5 py-12">
        <section className="w-full rounded-2xl border border-risk/20 bg-surface p-7 text-center shadow-panel sm:p-10">
          <div className="mx-auto grid size-12 place-items-center rounded-full bg-risk-soft text-risk"><AlertCircle className="size-5" /></div>
          <h1 className="mt-5 text-xl font-semibold">量化数据暂时无法加载</h1>
          <p className="mt-2 text-sm leading-6 text-ink-muted">{overview.error.message}</p>
          <button type="button" onClick={() => void overview.refetch()} className="mt-6 inline-flex h-10 items-center gap-2 rounded-lg border border-line bg-surface px-4 text-sm font-semibold text-ink hover:text-brand">
            <RefreshCcw className="size-4" />重新读取
          </button>
        </section>
      </div>
    );
  }
  return <QuantBody overview={overview.data} />;
}

function QuantBody({ overview }: { overview: QuantOverview }) {
  const [symbol, setSymbolState] = useState(() => initialSymbol(overview));
  const [strategy, setStrategy] = useState(overview.signal_strategy.name);
  const spec = overview.strategies.find((s) => s.name === strategy)!;
  const [paramsByStrategy, setParamsByStrategy] = useState<Record<string, Record<string, number>>>(() =>
    Object.fromEntries(overview.strategies.map((s) => [s.name, { ...s.defaults, ...(s.name === overview.signal_strategy.name ? overview.signal_strategy.params : {}) }])),
  );
  const params = paramsByStrategy[strategy]!;
  const invalid = strategy === "donchian" && params.exit! >= params.entry!;

  const setSymbol = (next: string) => {
    setSymbolState(next);
    const url = new URL(window.location.href);
    url.searchParams.set("symbol", next);
    window.history.replaceState({}, "", url);
  };

  const backtest = useQuery({
    queryKey: ["quant-backtest", symbol, strategy, params],
    queryFn: () => loadQuantBacktest(symbol, strategy, params),
    enabled: Boolean(symbol) && !invalid,
    staleTime: 10 * 60_000,
    retry: false,
    placeholderData: (previous) => previous,
  });
  const selected = overview.instruments.find((i) => i.symbol === symbol);

  return (
    <div className="mx-auto max-w-6xl px-4 py-7 sm:px-7 lg:py-10">
      <p className="text-[11px] font-semibold tracking-[0.14em] text-brand">QUANT</p>
      <h1 className="mt-1 text-3xl font-semibold tracking-[-0.035em]">中长期量化</h1>
      <p className="mt-2 max-w-3xl text-sm leading-6 text-ink-muted">
        趋势跟踪策略的研究与模拟盘：第 t 天收盘出信号、第 t+1 天开盘成交，含手续费和滑点；{overview.split_date} 之后为样本外。
        <span className="text-ink">这里只是研究和纸面模拟，不构成买卖建议，也不会下任何真实订单。</span>
      </p>

      <SignalsTable overview={overview} selected={symbol} onSelect={setSymbol} />

      <section className="mt-6 rounded-xl border border-line bg-surface p-5 sm:p-6" aria-labelledby="quant-backtest-title">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <h2 id="quant-backtest-title" className="text-sm font-semibold">回测</h2>
          {backtest.data && (
            <p className="text-xs text-ink-muted">
              {backtest.data.series[0]?.date} — {backtest.data.series.at(-1)?.date} · 单边手续费 {pct(backtest.data.costs.fee, 3)} + 滑点 {pct(backtest.data.costs.slippage, 2)} · 复权价
            </p>
          )}
        </div>

        <div className="mt-4 flex flex-wrap items-end gap-3">
          <label className="text-xs text-ink-muted">
            标的
            <select value={symbol} onChange={(e) => setSymbol(e.target.value)} className="mt-1 block h-9 rounded-lg border border-line bg-surface px-2 text-sm text-ink">
              {overview.instruments.filter((i) => i.available).map((i) => (
                <option key={i.symbol} value={i.symbol}>{i.name}（{i.symbol}）</option>
              ))}
            </select>
          </label>
          <label className="text-xs text-ink-muted">
            策略
            <select value={strategy} onChange={(e) => setStrategy(e.target.value)} className="mt-1 block h-9 rounded-lg border border-line bg-surface px-2 text-sm text-ink">
              {overview.strategies.map((s) => <option key={s.name} value={s.name}>{s.label}</option>)}
            </select>
          </label>
          {Object.keys(spec.defaults).map((key) => (
            <label key={key} className="text-xs text-ink-muted">
              {PARAM_LABELS[key] ?? key}
              <select value={params[key]} aria-label={PARAM_LABELS[key] ?? key}
                onChange={(e) => setParamsByStrategy((all) => ({ ...all, [strategy]: { ...all[strategy], [key]: Number(e.target.value) } }))}
                className="mt-1 block h-9 rounded-lg border border-line bg-surface px-2 text-sm text-ink tabular-nums">
                {[...new Set([...spec.grid[key]!, params[key]!])].sort((x, y) => x - y).map((v) => <option key={v} value={v}>{v} 日</option>)}
              </select>
            </label>
          ))}
          {backtest.isFetching && <span className="pb-2 text-xs text-ink-muted">计算中…</span>}
        </div>
        {invalid && <p className="mt-3 text-sm text-risk">离场天数要小于入场天数。</p>}
        {backtest.isError && !invalid && <p className="mt-3 text-sm text-risk">{backtest.error.message}</p>}
        {backtest.data && !invalid && <BacktestBody data={backtest.data} />}
      </section>

      {selected?.available && !invalid && <QuantSweepPanel symbol={symbol} strategy={strategy} current={params} />}

      <PaperSection />

      <div className="mt-8 flex items-start gap-3 rounded-xl bg-sidebar p-4 text-xs leading-5 text-sidebar-muted">
        <TerminalSquare className="mt-0.5 size-4 shrink-0 text-white" aria-hidden="true" />
        <div>
          <p>页面只读本地数据，不会自动下载或交易。更新数据和跑模拟盘请在终端运行：</p>
          <code className="mt-1 block text-white">finance-lab quant data update</code>
          <code className="block text-white">finance-lab quant paper run</code>
        </div>
      </div>
    </div>
  );
}

const PARAM_LABELS: Record<string, string> = { window: "均线天数", entry: "入场：创 N 日新高", exit: "离场：跌破 M 日新低" };

function SignalsTable({ overview, selected, onSelect }: { overview: QuantOverview; selected: string; onSelect: (symbol: string) => void }) {
  const { signal_strategy: s } = overview;
  return (
    <section className="mt-6 rounded-xl border border-line bg-surface" aria-labelledby="quant-signals-title">
      <div className="border-b border-line px-5 py-4">
        <h2 id="quant-signals-title" className="text-sm font-semibold">当前信号</h2>
        <p className="mt-1 text-xs text-ink-muted">
          {s.label}（{Object.entries(s.params).map(([k, v]) => `${PARAM_LABELS[k] ?? k} ${v}`).join("，")}）· 收盘价在均线上方 = 持有，下方 = 空仓 · 点一行看它的回测
        </p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-ink-muted">
            <tr className="border-b border-line">
              <th className="px-5 py-2 font-normal">标的</th>
              <th className="px-3 py-2 font-normal">最新数据</th>
              <th className="px-3 py-2 font-normal">信号</th>
              <th className="px-3 py-2 text-right font-normal">距离均线</th>
              <th className="px-3 py-2 font-normal">上次变化</th>
              <th className="px-5 py-2 font-normal">模拟盘</th>
            </tr>
          </thead>
          <tbody>
            {overview.instruments.map((inst) => (
              <SignalRow key={inst.symbol} inst={inst} active={inst.symbol === selected} onSelect={onSelect} />
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function SignalRow({ inst, active, onSelect }: { inst: QuantInstrument; active: boolean; onSelect: (symbol: string) => void }) {
  const distance = inst.detail?.distance ?? null;
  return (
    <tr className={`border-b border-line last:border-b-0 ${active ? "bg-brand-soft" : inst.available ? "hover:bg-canvas" : ""}`}>
      <td className="px-5 py-2.5">
        {inst.available ? (
          <button type="button" onClick={() => onSelect(inst.symbol)} className="text-left font-semibold hover:text-brand hover:underline">
            {inst.name}
          </button>
        ) : <span className="font-semibold text-ink-muted">{inst.name}</span>}
        <span className="ml-2 text-xs text-ink-muted">{inst.symbol} · {KIND_LABELS[inst.kind] ?? inst.kind}</span>
      </td>
      <td className="px-3 py-2.5 text-xs tabular-nums text-ink-muted">{inst.last_date ?? "无数据"}</td>
      <td className="px-3 py-2.5">
        {inst.available && (
          <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${inst.holding ? "bg-risk-soft text-risk" : "bg-surface-muted text-ink"}`}>
            {inst.holding ? "持有" : "空仓"}
          </span>
        )}
      </td>
      <td className="px-3 py-2.5 text-right tabular-nums">{pct(distance, 1, true)}</td>
      <td className="px-3 py-2.5 text-xs tabular-nums text-ink-muted">{inst.last_change ?? "—"}</td>
      <td className="px-5 py-2.5 text-xs">{inst.paper ? "✓" : ""}</td>
    </tr>
  );
}

function BacktestBody({ data }: { data: QuantBacktest }) {
  const windows = (["full", "is", "oos"] as QuantWindow[]).filter((w) => data.metrics[w]);
  return (
    <>
      <div className="mt-4 overflow-hidden rounded-lg border border-line">
        <QuantEquityChart series={data.series} splitDate={data.split_date} />
      </div>

      <div className="mt-5 overflow-x-auto">
        <table className="w-full min-w-[560px] text-sm tabular-nums">
          <thead className="text-xs text-ink-muted">
            <tr>
              <th />
              {windows.map((w) => (
                <th key={w} colSpan={2} className="border-b border-line px-2 py-1 text-center font-semibold text-ink">
                  {WINDOW_LABELS[w]}
                  <span className="ml-1 font-normal text-ink-muted">{data.metrics[w]!.strategy.start.slice(0, 4)}–{data.metrics[w]!.strategy.end.slice(0, 4)}</span>
                </th>
              ))}
            </tr>
            <tr>
              <th />
              {windows.flatMap((w) => [
                <th key={`${w}s`} className="px-2 py-1 text-right font-normal">策略</th>,
                <th key={`${w}b`} className="px-2 py-1 text-right font-normal">买入持有</th>,
              ])}
            </tr>
          </thead>
          <tbody>
            {METRIC_ROWS.map((row) => (
              <tr key={row.key} className="border-t border-line">
                <th className="py-1.5 pr-3 text-left text-xs font-normal text-ink-muted">{row.label}</th>
                {windows.flatMap((w) => {
                  const m = data.metrics[w]!;
                  return [
                    <td key={`${w}s`} className="px-2 py-1.5 text-right font-semibold">{row.format(m.strategy[row.key])}</td>,
                    <td key={`${w}b`} className="px-2 py-1.5 text-right text-ink-muted">{row.format(m.benchmark[row.key])}</td>,
                  ];
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <details className="mt-4 rounded-lg border border-line">
        <summary className="cursor-pointer px-4 py-2.5 text-sm font-semibold">全部 {data.trades.length} 笔交易</summary>
        <div className="max-h-80 overflow-auto border-t border-line">
          <table className="w-full text-xs tabular-nums">
            <thead className="sticky top-0 bg-surface text-left text-ink-muted">
              <tr>
                <th className="px-4 py-1.5 font-normal">买入</th>
                <th className="px-3 py-1.5 text-right font-normal">买入价</th>
                <th className="px-3 py-1.5 font-normal">卖出</th>
                <th className="px-3 py-1.5 text-right font-normal">卖出价</th>
                <th className="px-4 py-1.5 text-right font-normal">收益</th>
              </tr>
            </thead>
            <tbody>
              {[...data.trades].reverse().map((t) => (
                <tr key={t.entry_date} className="border-t border-line">
                  <td className="px-4 py-1.5">{t.entry_date}</td>
                  <td className="px-3 py-1.5 text-right">{num(t.entry_price)}</td>
                  <td className="px-3 py-1.5">{t.exit_date ?? "持有中"}</td>
                  <td className="px-3 py-1.5 text-right">{num(t.exit_price)}</td>
                  <td className={`px-4 py-1.5 text-right font-semibold ${t.return >= 0 ? "text-risk" : "text-brand"}`}>{pct(t.return, 1, true)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}

function PaperSection() {
  const paper = useQuery({ queryKey: ["quant-paper"], queryFn: loadQuantPaper, retry: false });
  return (
    <section className="mt-6 rounded-xl border border-line bg-surface p-5 sm:p-6" aria-labelledby="quant-paper-title">
      <h2 id="quant-paper-title" className="text-sm font-semibold">模拟盘</h2>
      <p className="mt-1 text-xs text-ink-muted">虚拟本金平分给各标的，每周运行一次；信号在下一个交易日开盘按回测同样的成本成交。</p>
      {paper.isPending && <p className="mt-4 text-sm text-ink-muted">正在读取模拟盘…</p>}
      {paper.isError && <p className="mt-4 text-sm text-risk">{paper.error.message}</p>}
      {paper.data && !paper.data.available && (
        <p className="mt-4 rounded-xl border border-dashed border-line p-6 text-center text-sm text-ink-muted">
          还没有模拟盘记录。运行 <code>finance-lab quant paper run</code> 开始。
        </p>
      )}
      {paper.data?.available && <PaperBody data={paper.data} />}
    </section>
  );
}

function PaperBody({ data }: { data: QuantPaper }) {
  const last = data.runs.at(-1)!;
  const change = last.total / data.init_cash - 1;
  const tiles = [
    { label: "当前净值", value: money(last.total), note: pct(change, 2, true) },
    { label: "最近运行", value: last.run_date, note: `共 ${data.runs.length} 次` },
    { label: "持仓标的", value: `${data.positions.filter((p) => p.holding).length} / ${data.positions.length}`, note: "其余为现金" },
    { label: "成交笔数", value: String(data.fills.length), note: "全部为模拟成交" },
  ];
  return (
    <>
      <div className="mt-4 grid grid-cols-2 overflow-hidden rounded-xl border border-line lg:grid-cols-4">
        {tiles.map((t) => (
          <div key={t.label} className="border-b border-r border-line p-4 last:border-r-0 lg:border-b-0">
            <p className="text-xs text-ink-muted">{t.label}</p>
            <p className="mt-2 text-xl font-semibold tabular-nums">{t.value}</p>
            <p className="mt-1 text-xs tabular-nums text-ink-muted">{t.note}</p>
          </div>
        ))}
      </div>
      {data.runs.length > 1 ? <NavLine runs={data.runs} init={data.init_cash} /> : (
        <p className="mt-3 flex items-center gap-2 text-xs text-ink-muted"><LineChart className="size-3.5" aria-hidden="true" />净值曲线要等第二次运行后才会出现。</p>
      )}

      <div className="mt-5 overflow-x-auto">
        <table className="w-full text-sm tabular-nums">
          <thead className="text-left text-xs text-ink-muted">
            <tr className="border-b border-line">
              <th className="py-2 pr-3 font-normal">标的</th>
              <th className="px-3 py-2 font-normal">状态</th>
              <th className="px-3 py-2 font-normal">最新信号</th>
              <th className="px-3 py-2 text-right font-normal">距离均线</th>
              <th className="px-3 py-2 text-right font-normal">市值</th>
              <th className="py-2 pl-3 text-right font-normal">收益</th>
            </tr>
          </thead>
          <tbody>
            {data.positions.map((p) => (
              <tr key={p.symbol} className="border-b border-line last:border-b-0">
                <td className="py-2 pr-3"><span className="font-semibold">{p.name}</span><span className="ml-2 text-xs text-ink-muted">{p.symbol}</span></td>
                <td className="px-3 py-2 text-xs">{p.holding ? "持仓" : "现金"}</td>
                <td className="px-3 py-2 text-xs">{p.target == null ? "—" : `${p.target ? "持有" : "空仓"}${p.signal_status === "pending" ? "（待下次开盘成交）" : ""}`}</td>
                <td className="px-3 py-2 text-right">{pct(p.detail.distance, 1, true)}</td>
                <td className="px-3 py-2 text-right">{money(p.value)}</td>
                <td className="py-2 pl-3 text-right">{p.value != null && p.init_cash ? pct(p.value / p.init_cash - 1, 2, true) : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {data.fills.length > 0 && (
        <details className="mt-4 rounded-lg border border-line">
          <summary className="cursor-pointer px-4 py-2.5 text-sm font-semibold">成交记录（{data.fills.length}）</summary>
          <table className="w-full border-t border-line text-xs tabular-nums">
            <tbody>
              {data.fills.map((f) => (
                <tr key={f.id} className="border-b border-line last:border-b-0">
                  <td className="px-4 py-1.5">{f.fill_date}</td>
                  <td className="px-3 py-1.5">{f.name}</td>
                  <td className="px-3 py-1.5">{f.side === "buy" ? "买入" : "卖出"}</td>
                  <td className="px-3 py-1.5 text-right">{num(f.price, 3)}</td>
                  <td className="px-4 py-1.5 text-right text-ink-muted">信号日 {f.signal_date}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </>
  );
}

function NavLine({ runs, init }: { runs: QuantPaper["runs"]; init: number }) {
  const W = 720, H = 140, PAD = { top: 10, right: 70, bottom: 20, left: 8 };
  const values = [...runs.map((r) => r.total), init];
  const lo = Math.min(...values), hi = Math.max(...values);
  const span = hi - lo || 1;
  const x = (i: number) => PAD.left + (i / (runs.length - 1)) * (W - PAD.left - PAD.right);
  const y = (v: number) => PAD.top + (1 - (v - lo) / span) * (H - PAD.top - PAD.bottom);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="mt-4 h-auto w-full" role="img" aria-label="模拟盘净值">
      <line x1={PAD.left} x2={W - PAD.right} y1={y(init)} y2={y(init)} stroke="var(--color-line)" strokeDasharray="4 4" />
      <text x={W - PAD.right + 6} y={y(init) + 3} fontSize={10} fill="var(--color-ink-muted)">本金 {money(init)}</text>
      <polyline points={runs.map((r, i) => `${x(i)},${y(r.total)}`).join(" ")} fill="none" stroke="var(--color-brand)" strokeWidth={2} />
      {runs.map((r, i) => (
        <circle key={r.run_date} cx={x(i)} cy={y(r.total)} r={4} fill="var(--color-brand)" stroke="var(--color-surface)" strokeWidth={2}>
          <title>{`${r.run_date}：${money(r.total)}`}</title>
        </circle>
      ))}
      <text x={PAD.left} y={H - 4} fontSize={10} fill="var(--color-ink-muted)">{runs[0]!.run_date}</text>
      <text x={W - PAD.right} y={H - 4} fontSize={10} textAnchor="end" fill="var(--color-ink-muted)">{runs.at(-1)!.run_date}</text>
    </svg>
  );
}
