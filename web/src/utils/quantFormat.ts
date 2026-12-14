export function pct(value: number | null | undefined, digits = 1, signed = false): string {
  if (value == null || Number.isNaN(value)) return "—";
  const text = `${(value * 100).toFixed(digits)}%`;
  return signed && value > 0 ? `+${text}` : text;
}

export function num(value: number | null | undefined, digits = 2): string {
  if (value == null || Number.isNaN(value)) return "—";
  return value.toFixed(digits);
}

export function money(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "—";
  return value.toLocaleString("zh-CN", { maximumFractionDigits: 0 });
}

export const METRIC_ROWS: { key: "cagr" | "sharpe" | "max_drawdown" | "ann_vol" | "calmar" | "exposure" | "trades_per_year" | "total_return"; label: string; format: (v: number | null) => string }[] = [
  { key: "total_return", label: "总收益", format: (v) => pct(v) },
  { key: "cagr", label: "年化收益", format: (v) => pct(v) },
  { key: "ann_vol", label: "年化波动", format: (v) => pct(v) },
  { key: "sharpe", label: "夏普比率", format: (v) => num(v) },
  { key: "max_drawdown", label: "最大回撤", format: (v) => pct(v) },
  { key: "calmar", label: "卡玛比率", format: (v) => num(v) },
  { key: "exposure", label: "持仓时间占比", format: (v) => pct(v, 0) },
  { key: "trades_per_year", label: "每年交易次数", format: (v) => num(v, 1) },
];

export const WINDOW_LABELS = { full: "全区间", is: "样本内", oos: "样本外" } as const;

export const KIND_LABELS: Record<string, string> = { index: "指数", etf: "ETF", stock: "个股", crypto: "加密" };
