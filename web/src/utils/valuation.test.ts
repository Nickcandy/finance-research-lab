import { describe, expect, it } from "vitest";
import { breakdown, scenario, slugify } from "./valuation";

describe("breakdown", () => {
  it("matches the worked example in lesson 5", () => {
    const result = breakdown({ marketCap: 1000, netProfit: 50, oneOff: 0, depreciation: 0, maintenanceCapex: 0, netCash: 0, requiredReturn: 10 })!;
    expect(result.noGrowthValue).toBeCloseTo(500);
    expect(result.coverage).toBeCloseTo(0.5);
    expect(result.growthPremium).toBeCloseTo(0.5);
    expect(result.normalisedPe).toBeCloseTo(20);
  });

  it("removes one-offs, adds D&A, subtracts maintenance capex and adds net cash", () => {
    const result = breakdown({ marketCap: 2000, netProfit: 150, oneOff: 55, depreciation: 30, maintenanceCapex: 25, netCash: 100, requiredReturn: 10 })!;
    expect(result.ownerEarnings).toBeCloseTo(100);
    expect(result.fundamentalValue).toBeCloseTo(1100);
    expect(result.coverage).toBeCloseTo(0.55);
  });

  it("treats negative owner earnings as zero value and needs the key inputs", () => {
    const result = breakdown({ marketCap: 100, netProfit: -5, oneOff: null, depreciation: null, maintenanceCapex: null, netCash: 20, requiredReturn: 10 })!;
    expect(result.noGrowthValue).toBe(0);
    expect(result.coverage).toBeCloseTo(0.2);
    expect(result.normalisedPe).toBeNull();
    expect(breakdown({ marketCap: null, netProfit: 1, oneOff: 0, depreciation: 0, maintenanceCapex: 0, netCash: 0, requiredReturn: 10 })).toBeNull();
    expect(breakdown({ marketCap: 10, netProfit: 1, oneOff: 0, depreciation: 0, maintenanceCapex: 0, netCash: 0, requiredReturn: 0 })).toBeNull();
  });
});

describe("scenario", () => {
  it("is growth plus dividend when the PE does not change", () => {
    const result = scenario(20, 2, { growth: 8, exitPe: 20 })!;
    expect(result.valuationChange).toBeCloseTo(0);
    expect(result.annualReturn).toBeCloseTo(0.1);
    expect(result.priceMultiple).toBeCloseTo(1.08 ** 10);
  });

  it("compounds a re-rating over ten years", () => {
    const result = scenario(40, 0, { growth: 10, exitPe: 20 })!;
    expect(result.valuationChange).toBeCloseTo(0.5 ** 0.1 - 1);
    expect(result.priceMultiple).toBeCloseTo(1.1 ** 10 * 0.5);
    expect(scenario(null, 0, { growth: 10, exitPe: 20 })).toBeNull();
  });
});

it("slugify keeps ascii words and digits", () => {
  expect(slugify("WuXi AppTec 603259")).toBe("wuxi-apptec-603259");
  expect(slugify("药明康德")).toBe("");
});
