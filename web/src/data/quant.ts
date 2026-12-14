export interface QuantStrategy {
  name: string;
  label: string;
  defaults: Record<string, number>;
  grid: Record<string, number[]>;
}

export interface QuantInstrument {
  symbol: string;
  name: string;
  kind: "index" | "etf" | "stock" | "crypto";
  paper: boolean;
  available: boolean;
  first_date?: string;
  last_date?: string;
  close?: number | null;
  holding?: boolean;
  last_change?: string | null;
  detail?: Record<string, number | null>;
}

export interface QuantOverview {
  split_date: string;
  signal_strategy: { name: string; label: string; params: Record<string, number> };
  strategies: QuantStrategy[];
  instruments: QuantInstrument[];
}

export interface QuantMetrics {
  start: string;
  end: string;
  total_return: number | null;
  cagr: number | null;
  ann_vol: number | null;
  sharpe: number | null;
  max_drawdown: number | null;
  calmar: number | null;
  exposure: number | null;
  trades_per_year: number | null;
}

export interface QuantPoint {
  date: string;
  equity: number;
  benchmark: number;
  drawdown: number;
  benchmark_drawdown: number;
}

export interface QuantTrade {
  entry_date: string;
  entry_price: number;
  exit_date: string | null;
  exit_price: number | null;
  pnl: number;
  return: number;
  status: string;
}

export type QuantWindow = "full" | "is" | "oos";

export interface QuantBacktest {
  symbol: string;
  name: string;
  strategy: string;
  params: Record<string, number>;
  split_date: string;
  costs: { fee: number; slippage: number };
  series: QuantPoint[];
  metrics: Partial<Record<QuantWindow, { strategy: QuantMetrics; benchmark: QuantMetrics }>>;
  trades: QuantTrade[];
}

export interface QuantSweep {
  symbol: string;
  strategy: string;
  params: string[];
  windows: QuantWindow[];
  rows: Record<string, number | null>[];
}

export interface QuantPosition {
  symbol: string;
  name: string;
  bar_date: string;
  close: number | null;
  cash: number | null;
  shares: number | null;
  value: number | null;
  init_cash: number | null;
  holding: boolean;
  target: boolean | null;
  signal_status: string | null;
  detail: Record<string, number>;
}

export interface QuantFill {
  id: number;
  symbol: string;
  name: string;
  signal_date: string;
  fill_date: string;
  side: "buy" | "sell";
  price: number;
  shares: number;
  fee: number;
}

export interface QuantPaper {
  available: boolean;
  init_cash: number;
  strategy?: { name: string; params: Record<string, number> };
  runs: { run_date: string; total: number }[];
  positions: QuantPosition[];
  fills: QuantFill[];
}

async function getJson<T>(url: string, fallback: string): Promise<T> {
  const response = await fetch(url, { headers: { Accept: "application/json" }, cache: "no-store" });
  if (!response.ok) {
    const payload = (await response.json().catch(() => ({}))) as { message?: string };
    throw new Error(payload.message || `${fallback}（HTTP ${response.status}）`);
  }
  return response.json() as Promise<T>;
}

export const loadQuantOverview = () => getJson<QuantOverview>("/api/quant/overview", "量化概览读取失败");
export const loadQuantPaper = () => getJson<QuantPaper>("/api/quant/paper", "模拟盘读取失败");

export function loadQuantBacktest(symbol: string, strategy: string, params: Record<string, number>) {
  const query = new URLSearchParams({ symbol, strategy });
  for (const [key, value] of Object.entries(params)) query.set(key, String(value));
  return getJson<QuantBacktest>(`/api/quant/backtest?${query}`, "回测失败");
}

export function loadQuantSweep(symbol: string, strategy: string) {
  const query = new URLSearchParams({ symbol, strategy });
  return getJson<QuantSweep>(`/api/quant/sweep?${query}`, "参数网格计算失败");
}
