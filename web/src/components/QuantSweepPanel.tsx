import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { loadQuantSweep, type QuantSweep, type QuantWindow } from "../data/quant";
import { num, WINDOW_LABELS } from "../utils/quantFormat";

/** Sharpe over the whole parameter grid, in-sample vs out-of-sample, against buy-and-hold. */
export function QuantSweepPanel({ symbol, strategy, current }: { symbol: string; strategy: string; current: Record<string, number> }) {
  const query = useQuery({ queryKey: ["quant-sweep", symbol, strategy], queryFn: () => loadQuantSweep(symbol, strategy), staleTime: 10 * 60_000, retry: false });

  return (
    <section className="mt-6 rounded-xl border border-line bg-surface p-5 sm:p-6" aria-labelledby="quant-sweep-title">
      <h2 id="quant-sweep-title" className="text-sm font-semibold">参数敏感性</h2>
      <p className="mt-1 text-xs text-ink-muted">看一整片区域，不挑最好的那个点。只有一个点好看、旁边都差，多半是巧合。</p>
      {query.isPending && <p className="mt-4 text-sm text-ink-muted">正在跑整张参数网格（首次约几秒）…</p>}
      {query.isError && <p className="mt-4 text-sm text-risk">{query.error.message}</p>}
      {query.data && (query.data.strategy === "ma" ? <MaSweep data={query.data} current={current} /> : <GridSweep data={query.data} current={current} />)}
    </section>
  );
}

function beats(data: QuantSweep, window: QuantWindow) {
  const rows = data.rows.filter((r) => r[`${window}_sharpe`] != null);
  const won = rows.filter((r) => r[`${window}_sharpe`]! > r[`${window}_bench_sharpe`]!).length;
  return { won, total: rows.length };
}

function Summary({ data }: { data: QuantSweep }) {
  return (
    <div className="mt-4 flex flex-wrap gap-2">
      {data.windows.map((w) => {
        const { won, total } = beats(data, w);
        return (
          <span key={w} className="rounded-full bg-surface-muted px-3 py-1 text-xs">
            {WINDOW_LABELS[w]}：<span className="font-semibold tabular-nums">{won} / {total}</span> 组参数夏普跑赢买入持有
          </span>
        );
      })}
    </div>
  );
}

const LINE_COLORS: Partial<Record<QuantWindow, string>> = { is: "var(--color-info)", oos: "var(--color-warning)" };

function MaSweep({ data, current }: { data: QuantSweep; current: Record<string, number> }) {
  const W = 720, H = 240, PAD = { top: 12, right: 58, bottom: 28, left: 8 };
  const windows = data.windows.filter((w) => w !== "full");
  const shown = windows.length ? windows : (["full"] as QuantWindow[]);
  const xs = data.rows.map((r) => r.window!);
  const ys = data.rows.flatMap((r) => shown.flatMap((w) => [r[`${w}_sharpe`], r[`${w}_bench_sharpe`]])).filter((v): v is number => v != null);
  const lo = Math.min(...ys, 0), hi = Math.max(...ys);
  const span = hi - lo || 1;
  const x = (v: number) => PAD.left + ((v - xs[0]!) / (xs[xs.length - 1]! - xs[0]! || 1)) * (W - PAD.left - PAD.right);
  const y = (v: number) => PAD.top + (1 - (v - lo) / span) * (H - PAD.top - PAD.bottom);
  const ticks = [lo, (lo + hi) / 2, hi];
  const colorOf = (w: QuantWindow) => LINE_COLORS[w] ?? "var(--color-brand)";

  return (
    <>
      <Summary data={data} />
      <div className="mt-4 overflow-hidden rounded-lg border border-line">
        <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="均线天数与夏普比率">
          {ticks.map((v) => (
            <g key={v}>
              <line x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} stroke="var(--color-line)" strokeWidth={0.5} />
              <text x={W - PAD.right + 6} y={y(v) + 3} fontSize={10} fill="var(--color-ink-muted)">{v.toFixed(2)}</text>
            </g>
          ))}
          {current.window != null && (
            <line x1={x(current.window)} x2={x(current.window)} y1={PAD.top} y2={H - PAD.bottom} stroke="var(--color-ink)" strokeOpacity={0.3} strokeDasharray="2 3" />
          )}
          {shown.map((w) => {
            const bench = data.rows[0]?.[`${w}_bench_sharpe`];
            const pts = data.rows.filter((r) => r[`${w}_sharpe`] != null);
            return (
              <g key={w}>
                {bench != null && <line x1={PAD.left} x2={W - PAD.right} y1={y(bench)} y2={y(bench)} stroke={colorOf(w)} strokeDasharray="5 4" strokeWidth={1} />}
                <polyline points={pts.map((r) => `${x(r.window!)},${y(r[`${w}_sharpe`]!)}`).join(" ")} fill="none" stroke={colorOf(w)} strokeWidth={2} />
                {pts.map((r) => (
                  <circle key={r.window} cx={x(r.window!)} cy={y(r[`${w}_sharpe`]!)} r={4} fill={colorOf(w)} stroke="var(--color-surface)" strokeWidth={2}>
                    <title>{`${WINDOW_LABELS[w]} · ${r.window} 日均线：夏普 ${num(r[`${w}_sharpe`])}（买入持有 ${num(bench)}）`}</title>
                  </circle>
                ))}
              </g>
            );
          })}
          {data.rows.map((r) => (
            <text key={r.window} x={x(r.window!)} y={H - 10} fontSize={10} textAnchor="middle" fill="var(--color-ink-muted)">{r.window}</text>
          ))}
        </svg>
        <p className="flex flex-wrap gap-x-4 border-t border-line px-3 py-1.5 text-[11px] text-ink-muted">
          {shown.map((w) => (
            <span key={w}><span className="mr-1.5 inline-block h-0.5 w-3 align-middle" style={{ background: colorOf(w) }} />{WINDOW_LABELS[w]}</span>
          ))}
          <span>虚线 = 同区间买入持有的夏普 · 横轴 = 均线天数 · 竖点线 = 当前参数</span>
        </p>
      </div>
    </>
  );
}

function GridSweep({ data, current }: { data: QuantSweep; current: Record<string, number> }) {
  const [window, setWindow] = useState<QuantWindow>(data.windows.includes("oos") ? "oos" : "full");
  const entries = [...new Set(data.rows.map((r) => r.entry!))].sort((a, b) => a - b);
  const exits = [...new Set(data.rows.map((r) => r.exit!))].sort((a, b) => a - b);
  const cell = new Map(data.rows.map((r) => [`${r.entry}-${r.exit}`, r]));
  const bench = data.rows[0]?.[`${window}_bench_sharpe`] ?? 0;
  const diffs = data.rows.map((r) => r[`${window}_sharpe`]).filter((v): v is number => v != null).map((v) => Math.abs(v - bench));
  const scale = Math.max(...diffs, 0.1);

  return (
    <>
      <Summary data={data} />
      <div className="mt-4 flex gap-1" role="tablist" aria-label="评估区间">
        {data.windows.map((w) => (
          <button key={w} type="button" role="tab" aria-selected={window === w} onClick={() => setWindow(w)}
            className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${window === w ? "bg-brand text-white" : "bg-surface-muted text-ink-muted hover:text-ink"}`}>
            {WINDOW_LABELS[w]}
          </button>
        ))}
      </div>
      <div className="mt-3 overflow-x-auto">
        <table className="text-xs tabular-nums">
          <thead>
            <tr>
              <th className="px-2 py-1 text-left font-normal text-ink-muted">离场 ↓ / 入场 →</th>
              {entries.map((e) => <th key={e} className="px-2 py-1 font-semibold">{e}</th>)}
            </tr>
          </thead>
          <tbody>
            {exits.map((x) => (
              <tr key={x}>
                <th className="px-2 py-1 text-left font-semibold">{x}</th>
                {entries.map((e) => {
                  const row = cell.get(`${e}-${x}`);
                  const value = row?.[`${window}_sharpe`];
                  const isCurrent = current.entry === e && current.exit === x;
                  if (value == null) return <td key={e} className="p-0.5"><div className="h-8 w-14" /></td>;
                  const t = Math.min(1, Math.abs(value - bench) / scale);
                  const tone = value >= bench ? "var(--color-brand)" : "var(--color-risk)";
                  return (
                    <td key={e} className="p-0.5">
                      <div title={`入场 ${e} 日新高 / 离场 ${x} 日新低：夏普 ${num(value)}（买入持有 ${num(bench)}）`}
                        className={`grid h-8 w-14 place-items-center rounded ${isCurrent ? "ring-2 ring-ink" : ""}`}
                        style={{ background: `color-mix(in oklab, ${tone} ${Math.round(t * 55)}%, var(--color-surface-muted))` }}>
                        {num(value)}
                      </div>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-[11px] text-ink-muted">格子里是{WINDOW_LABELS[window]}夏普；绿 = 跑赢买入持有（{num(bench)}），红 = 跑输，颜色越深差距越大；黑框 = 当前参数。</p>
    </>
  );
}
