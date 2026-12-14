import { useState, type PointerEvent } from "react";
import type { QuantPoint } from "../data/quant";
import { pct } from "../utils/quantFormat";

const W = 760;
const TOP_H = 250;
const DD_H = 110;
const GAP = 18;
const PAD = { top: 10, right: 58, bottom: 22, left: 8 };
const H = PAD.top + TOP_H + GAP + DD_H + PAD.bottom;
const STRATEGY = "var(--color-brand)";
const BENCH = "var(--color-ink-muted)";

/** Weekly equity (log scale, both rebased to 1) over drawdown; dashed line = out-of-sample start. */
export function QuantEquityChart({ series, splitDate }: { series: QuantPoint[]; splitDate: string }) {
  const [hover, setHover] = useState<number | null>(null);
  if (series.length < 2) return null;

  const innerW = W - PAD.left - PAD.right;
  const x = (i: number) => PAD.left + (innerW * i) / (series.length - 1);

  const values = series.flatMap((p) => [p.equity, p.benchmark]).filter((v) => v > 0);
  const lo = Math.log(Math.min(...values));
  const hi = Math.log(Math.max(...values));
  const span = hi - lo || 1;
  const yTop = (v: number) => PAD.top + (1 - (Math.log(v) - lo) / span) * TOP_H;

  const ddMin = Math.min(...series.flatMap((p) => [p.drawdown, p.benchmark_drawdown]), -0.01);
  const ddTop = PAD.top + TOP_H + GAP;
  const yDd = (v: number) => ddTop + (v / ddMin) * DD_H;

  const path = (pick: (p: QuantPoint) => number, y: (v: number) => number) =>
    series.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(pick(p)).toFixed(1)}`).join("");
  const ddArea = `${path((p) => p.drawdown, yDd)}L${x(series.length - 1)},${ddTop}L${x(0)},${ddTop}Z`;

  const ticks = logTicks(Math.exp(lo), Math.exp(hi));
  const ddTicks = [0, ddMin / 2, ddMin];
  const splitIndex = series.findIndex((p) => p.date >= splitDate);
  const years = yearTicks(series);

  const onMove = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const svgX = ((event.clientX - box.left) / box.width) * W;
    const i = Math.round(((svgX - PAD.left) / innerW) * (series.length - 1));
    setHover(i >= 0 && i < series.length ? i : null);
  };
  const point = hover != null ? series[hover] : null;

  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full touch-none" role="img"
        aria-label="策略与买入持有的净值和回撤" onPointerMove={onMove} onPointerLeave={() => setHover(null)}>
        {ticks.map((v) => (
          <g key={`t${v}`}>
            <line x1={PAD.left} x2={W - PAD.right} y1={yTop(v)} y2={yTop(v)} stroke="var(--color-line)" strokeWidth={0.5} />
            <text x={W - PAD.right + 6} y={yTop(v) + 3} fontSize={10} fill="var(--color-ink-muted)">{formatMultiple(v)}</text>
          </g>
        ))}
        {ddTicks.map((v) => (
          <g key={`d${v}`}>
            <line x1={PAD.left} x2={W - PAD.right} y1={yDd(v)} y2={yDd(v)} stroke="var(--color-line)" strokeWidth={0.5} />
            <text x={W - PAD.right + 6} y={yDd(v) + 3} fontSize={10} fill="var(--color-ink-muted)">{pct(v, 0)}</text>
          </g>
        ))}
        <text x={PAD.left + 2} y={ddTop + 12} fontSize={10} fill="var(--color-ink-muted)">回撤</text>
        {years.map(({ i, label }) => (
          <text key={label} x={x(i)} y={H - 6} fontSize={10} textAnchor="middle" fill="var(--color-ink-muted)">{label}</text>
        ))}
        {splitIndex > 0 && (
          <g>
            <line x1={x(splitIndex)} x2={x(splitIndex)} y1={PAD.top} y2={ddTop + DD_H} stroke="var(--color-warning)" strokeDasharray="4 4" strokeWidth={1} />
            <text x={x(splitIndex) + 4} y={PAD.top + 10} fontSize={10} fill="var(--color-ink-muted)">样本外 →</text>
          </g>
        )}
        <path d={path((p) => p.benchmark, yTop)} fill="none" stroke={BENCH} strokeWidth={1.5} />
        <path d={path((p) => p.equity, yTop)} fill="none" stroke={STRATEGY} strokeWidth={2} />
        <path d={ddArea} fill={STRATEGY} fillOpacity={0.16} stroke="none" />
        <path d={path((p) => p.benchmark_drawdown, yDd)} fill="none" stroke={BENCH} strokeWidth={1} />
        <path d={path((p) => p.drawdown, yDd)} fill="none" stroke={STRATEGY} strokeWidth={1.5} />
        {point && hover != null && (
          <g pointerEvents="none">
            <line x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={ddTop + DD_H} stroke="var(--color-ink)" strokeOpacity={0.35} strokeWidth={1} />
            <circle cx={x(hover)} cy={yTop(point.equity)} r={4} fill={STRATEGY} stroke="var(--color-surface)" strokeWidth={2} />
            <circle cx={x(hover)} cy={yTop(point.benchmark)} r={4} fill={BENCH} stroke="var(--color-surface)" strokeWidth={2} />
          </g>
        )}
      </svg>
      {point && hover != null && (
        <div className="pointer-events-none absolute top-2 rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-panel"
          style={hover / series.length > 0.6 ? { left: 12 } : { right: 70 }}>
          <p className="font-semibold">{point.date} 当周</p>
          <p className="mt-1 tabular-nums"><Swatch color={STRATEGY} />策略 {formatMultiple(point.equity)} · 回撤 {pct(point.drawdown)}</p>
          <p className="tabular-nums"><Swatch color={BENCH} />买入持有 {formatMultiple(point.benchmark)} · 回撤 {pct(point.benchmark_drawdown)}</p>
        </div>
      )}
      <p className="flex flex-wrap gap-x-4 gap-y-1 border-t border-line px-3 py-1.5 text-[11px] text-ink-muted">
        <span><Swatch color={STRATEGY} />策略</span>
        <span><Swatch color={BENCH} />买入持有</span>
        <span><span className="mr-1.5 inline-block w-4 border-t border-dashed border-warning align-middle" />样本外起点</span>
        <span>净值按对数刻度、起点 = 1，周线采样（回撤取当周最低）</span>
      </p>
    </div>
  );
}

function Swatch({ color }: { color: string }) {
  return <span className="mr-1.5 inline-block h-0.5 w-3 align-middle" style={{ background: color }} />;
}

function formatMultiple(value: number) {
  return value >= 10 ? `${value.toFixed(0)}x` : `${value.toFixed(2)}x`;
}

function logTicks(min: number, max: number) {
  const candidates = [0.1, 0.2, 0.3, 0.5, 0.7, 1, 1.5, 2, 3, 5, 7, 10, 15, 20, 30, 50, 100, 200, 500, 1000];
  const inside = candidates.filter((v) => v >= min && v <= max);
  if (inside.length <= 5) return inside;
  const step = Math.ceil(inside.length / 5);
  return inside.filter((_, i) => i % step === 0);
}

function yearTicks(series: QuantPoint[]) {
  const first = Number(series[0]!.date.slice(0, 4));
  const last = Number(series[series.length - 1]!.date.slice(0, 4));
  const every = Math.max(1, Math.ceil((last - first) / 8));
  const out: { i: number; label: string }[] = [];
  let year = first + 1;
  series.forEach((p, i) => {
    const y = Number(p.date.slice(0, 4));
    if (y >= year && (y - first) % every === 0) {
      out.push({ i, label: String(y) });
      year = y + 1;
    } else if (y >= year) {
      year = y + 1;
    }
  });
  return out;
}
