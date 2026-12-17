/** Buy-side breakdown and ten-year scenarios (lessons 5 and 6). All money in one unit, e.g. 亿元. */

export interface BreakdownInputs {
  marketCap: number | null;
  netProfit: number | null; // 扣非净利润
  oneOff: number | null; // one-off / investment gains to remove
  depreciation: number | null;
  maintenanceCapex: number | null;
  netCash: number | null; // cash minus interest-bearing debt (negative = net debt)
  requiredReturn: number | null; // percent, e.g. 10
}

export interface Breakdown {
  ownerEarnings: number;
  noGrowthValue: number;
  fundamentalValue: number;
  coverage: number; // fraction of market value covered by today's earning power
  growthPremium: number; // 1 - coverage
  normalisedPe: number | null; // market value / owner earnings
  earningsYield: number | null; // owner earnings / market value
}

const n = (value: number | null | undefined) => (value == null || Number.isNaN(value) ? 0 : value);

export function breakdown(inputs: BreakdownInputs): Breakdown | null {
  const marketCap = n(inputs.marketCap);
  const rate = n(inputs.requiredReturn) / 100;
  if (marketCap <= 0 || rate <= 0 || inputs.netProfit == null) return null;
  const ownerEarnings = n(inputs.netProfit) - n(inputs.oneOff) + n(inputs.depreciation) - n(inputs.maintenanceCapex);
  const noGrowthValue = Math.max(0, ownerEarnings) / rate;
  const fundamentalValue = noGrowthValue + n(inputs.netCash);
  const coverage = fundamentalValue / marketCap;
  return {
    ownerEarnings,
    noGrowthValue,
    fundamentalValue,
    coverage,
    growthPremium: 1 - coverage,
    normalisedPe: ownerEarnings > 0 ? marketCap / ownerEarnings : null,
    earningsYield: ownerEarnings / marketCap,
  };
}

export interface ScenarioInputs {
  growth: number | null; // percent per year, ten years
  exitPe: number | null;
}

export interface ScenarioResult {
  valuationChange: number; // per year
  annualReturn: number; // per year, including dividends
  priceMultiple: number; // price after ten years / today
}

export const YEARS = 10;

/**
 * Annual return ≈ earnings growth + dividend yield + valuation change per year, where
 * valuation change = (exit PE / today's PE)^(1/10) − 1. Growth and re-rating compound together.
 */
export function scenario(todayPe: number | null, dividendYield: number | null, inputs: ScenarioInputs): ScenarioResult | null {
  if (!todayPe || todayPe <= 0 || inputs.growth == null || !inputs.exitPe || inputs.exitPe <= 0) return null;
  const g = inputs.growth / 100;
  const valuationChange = (inputs.exitPe / todayPe) ** (1 / YEARS) - 1;
  const priceGrowth = (1 + g) * (1 + valuationChange) - 1;
  return {
    valuationChange,
    annualReturn: priceGrowth + n(dividendYield) / 100,
    priceMultiple: (1 + priceGrowth) ** YEARS,
  };
}

/** Turn a name like "WuXi AppTec 603259" into a card id ("wuxi-apptec-603259"). */
export function slugify(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 48);
}
