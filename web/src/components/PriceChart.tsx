import type { ChartBar, PriceLevel } from "../data/technical";

const W = 720;
const H = 260;
const PAD = { top: 12, right: 56, bottom: 22, left: 8 };

/** Candles + MA20/MA60, with the nearest support/resistance and the reference stops drawn as lines. */
export function PriceChart({ bars, supports, resistances, stops }: {
  bars: ChartBar[];
  supports: PriceLevel[];
  resistances: PriceLevel[];
  stops: { long: number; short: number };
}) {
  if (bars.length < 2) return null;
  const levels = [
    ...supports.slice(0, 2).map((level) => ({ price: level.price, kind: "support" as const })),
    ...resistances.slice(0, 2).map((level) => ({ price: level.price, kind: "resistance" as const })),
  ];
  const prices = bars.flatMap((bar) => [bar.high, bar.low]);
  const lo = Math.min(...prices, ...levels.map((l) => l.price), stops.long);
  const hi = Math.max(...prices, ...levels.map((l) => l.price), stops.short);
  const span = hi - lo || 1;
  const innerW = W - PAD.left - PAD.right;
  const innerH = H - PAD.top - PAD.bottom;
  const step = innerW / bars.length;
  const x = (i: number) => PAD.left + step * i + step / 2;
  const y = (price: number) => PAD.top + (1 - (price - lo) / span) * innerH;
  const line = (key: "ma20" | "ma60") => bars
    .map((bar, i) => (bar[key] == null ? null : `${x(i).toFixed(1)},${y(bar[key]!).toFixed(1)}`))
    .filter(Boolean)
    .join(" ");
  const body = Math.max(1, step * 0.6);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => lo + span * t);

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="近期日线走势与关键价位">
      {ticks.map((price) => (
        <g key={price}>
          <line x1={PAD.left} x2={W - PAD.right} y1={y(price)} y2={y(price)} stroke="var(--color-line)" strokeWidth={0.5} />
          <text x={W - PAD.right + 6} y={y(price) + 3} fontSize={10} fill="var(--color-ink-muted)">{price.toFixed(2)}</text>
        </g>
      ))}
      {bars.map((bar, i) => {
        const up = bar.close >= bar.open;
        const color = up ? "var(--color-risk)" : "var(--color-brand)";
        return (
          <g key={bar.date}>
            <line x1={x(i)} x2={x(i)} y1={y(bar.high)} y2={y(bar.low)} stroke={color} strokeWidth={1} />
            <rect
              x={x(i) - body / 2}
              y={y(Math.max(bar.open, bar.close))}
              width={body}
              height={Math.max(1, Math.abs(y(bar.open) - y(bar.close)))}
              fill={up ? "var(--color-surface)" : color}
              stroke={color}
              strokeWidth={0.8}
            />
          </g>
        );
      })}
      <polyline points={line("ma20")} fill="none" stroke="var(--color-warning)" strokeWidth={1.4} />
      <polyline points={line("ma60")} fill="none" stroke="var(--color-info)" strokeWidth={1.4} />
      {levels.map((level) => (
        <line key={`${level.kind}-${level.price}`} x1={PAD.left} x2={W - PAD.right} y1={y(level.price)} y2={y(level.price)}
          stroke={level.kind === "support" ? "var(--color-brand)" : "var(--color-risk)"} strokeDasharray="5 4" strokeWidth={1} />
      ))}
      {[{ price: stops.long, label: "多头参考止损" }, { price: stops.short, label: "空头参考止损" }].map((stop) => (
        <g key={stop.label}>
          <line x1={PAD.left} x2={W - PAD.right} y1={y(stop.price)} y2={y(stop.price)} stroke="var(--color-ink-muted)" strokeDasharray="2 3" strokeWidth={1} />
          <text x={PAD.left + 4} y={y(stop.price) - 3} fontSize={10} fill="var(--color-ink-muted)">{stop.label} {stop.price.toFixed(2)}</text>
        </g>
      ))}
      <text x={PAD.left} y={H - 6} fontSize={10} fill="var(--color-ink-muted)">{bars[0]!.date}</text>
      <text x={W - PAD.right} y={H - 6} fontSize={10} textAnchor="end" fill="var(--color-ink-muted)">{bars[bars.length - 1]!.date}</text>
    </svg>
  );
}
