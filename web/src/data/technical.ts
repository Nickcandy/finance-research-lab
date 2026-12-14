export interface PriceLevel {
  price: number;
  touches: number;
  last_touched: string;
  distance_pct: number | null;
}

export interface StopPlan {
  atr_stop: number;
  level_stop: number | null;
  reference_stop: number;
  stop_distance_pct: number | null;
  first_target: number | null;
  reward_risk: number | null;
  note: string;
}

export interface ReturnDistribution {
  samples: number;
  up_probability: number | null;
  mean: number | null;
  median: number | null;
  worst: number | null;
  best: number | null;
}

export interface TechnicalSignal {
  bias: "bullish" | "bearish";
  name: string;
  detail: string;
}

export interface ChartBar {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  ma20: number | null;
  ma60: number | null;
}

export interface TechnicalAnalysis {
  symbol: string;
  name?: string;
  industry?: string;
  as_of: string;
  close: number;
  pct_chg: number | null;
  returns: Record<string, number | null>;
  indicators: Record<string, number | null>;
  trend: { state: "up" | "down" | "range" | "unknown"; label: string; reason: string };
  signals: TechnicalSignal[];
  bias: { bullish_count: number; bearish_count: number; label: string };
  supports: PriceLevel[];
  resistances: PriceLevel[];
  stops: { long: StopPlan; short: StopPlan };
  similar_setups:
    | { available: false; reason: string }
    | {
      available: true;
      condition: string;
      matched_days: number;
      forward_returns: Record<string, ReturnDistribution>;
      bracket: { long_win_rate: number | null; short_win_rate: number | null; resolved: number; timeouts: number };
      low_sample: boolean;
      method: string;
    };
  chart: ChartBar[];
  disclaimer: string;
}

export async function loadTechnical(symbol: string): Promise<TechnicalAnalysis> {
  const response = await fetch(`/api/stocks/${encodeURIComponent(symbol)}/technical`, {
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  if (!response.ok) {
    const payload = (await response.json().catch(() => ({}))) as { message?: string };
    throw new Error(payload.message || `技术面数据获取失败（HTTP ${response.status}）`);
  }
  return response.json() as Promise<TechnicalAnalysis>;
}
