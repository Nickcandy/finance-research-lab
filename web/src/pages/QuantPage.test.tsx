import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const metrics = (sharpe: number) => ({
  start: "2010-01-04", end: "2026-12-11", total_return: 1.2, cagr: 0.05, ann_vol: 0.18, sharpe,
  max_drawdown: -0.3, calmar: 0.17, exposure: 0.6, trades_per_year: 3,
});

const overview = {
  split_date: "2019-01-01",
  signal_strategy: { name: "ma", label: "均线过滤", params: { window: 200 } },
  strategies: [
    { name: "ma", label: "均线过滤", defaults: { window: 200 }, grid: { window: [180, 200, 220] } },
    { name: "donchian", label: "唐奇安突破", defaults: { entry: 100, exit: 50 }, grid: { entry: [60, 100], exit: [20, 50, 80] } },
  ],
  instruments: [
    { symbol: "000300.SH", name: "沪深300", kind: "index", paper: false, available: true, last_date: "2026-12-11", close: 4000, holding: true, last_change: "2026-11-02", detail: { ma: 3800, distance: 0.0526 } },
    { symbol: "BTC/USDT", name: "比特币", kind: "crypto", paper: true, available: false },
  ],
};

const backtest = {
  symbol: "000300.SH", name: "沪深300", strategy: "ma", params: { window: 200 }, split_date: "2019-01-01",
  costs: { fee: 0.00015, slippage: 0.0005 },
  series: [
    { date: "2018-12-28", equity: 1, benchmark: 1, drawdown: 0, benchmark_drawdown: 0 },
    { date: "2019-01-04", equity: 1.1, benchmark: 0.9, drawdown: -0.02, benchmark_drawdown: -0.1 },
  ],
  metrics: { full: { strategy: metrics(0.61), benchmark: metrics(0.39) }, oos: { strategy: metrics(0.13), benchmark: metrics(0.3) } },
  trades: [{ entry_date: "2019-01-07", entry_price: 3000, exit_date: null, exit_price: null, pnl: 10, return: 0.05, status: "Open" }],
};

const sweep = {
  symbol: "000300.SH", strategy: "ma", params: ["window"], windows: ["full", "is", "oos"],
  rows: [180, 200, 220].map((window) => ({ window, full_sharpe: 0.5, full_bench_sharpe: 0.4, is_sharpe: 0.8, is_bench_sharpe: 0.4, oos_sharpe: 0.1, oos_bench_sharpe: 0.3 })),
};

const paper = { available: false, init_cash: 100000, runs: [], positions: [], fills: [] };

describe("quant page", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("shows signals, backtest metrics, sensitivity and the empty paper account", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.startsWith("/api/auth/status")) return Promise.resolve(json({ auth_required: false, authenticated: true }));
      if (url.startsWith("/api/quant/overview")) return Promise.resolve(json(overview));
      if (url.startsWith("/api/quant/backtest")) return Promise.resolve(json(backtest));
      if (url.startsWith("/api/quant/sweep")) return Promise.resolve(json(sweep));
      if (url.startsWith("/api/quant/paper")) return Promise.resolve(json(paper));
      return Promise.resolve(json({ error: "endpoint_not_found" }, 404));
    });
    vi.stubGlobal("fetch", fetchMock);
    window.history.replaceState({}, "", "/quant");
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><App /></QueryClientProvider>);

    const signals = await screen.findByRole("region", { name: "当前信号" });
    expect(within(signals).getByText("持有")).toBeInTheDocument();
    expect(within(signals).getByText("+5.3%")).toBeInTheDocument();
    expect(within(signals).getByText("无数据")).toBeInTheDocument();

    expect(await screen.findByText("0.61")).toBeInTheDocument();
    expect(screen.getByText("全部 1 笔交易")).toBeInTheDocument();
    expect(await screen.findAllByText("3 / 3")).toHaveLength(2); // full + in-sample beat buy-and-hold
    expect(screen.getByText("0 / 3")).toBeInTheDocument(); // out-of-sample does not
    expect(screen.getByText(/还没有模拟盘记录/)).toBeInTheDocument();

    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("策略"), "donchian");
    await user.selectOptions(screen.getByLabelText("离场：跌破 M 日新低"), "80");
    await user.selectOptions(screen.getByLabelText("入场：创 N 日新高"), "60");
    expect(screen.getByText("离场天数要小于入场天数。")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalledWith(expect.stringContaining("entry=60&exit=80"), expect.anything());
  });

  it("explains when the quant module is unavailable", async () => {
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => Promise.resolve(
      String(input).startsWith("/api/auth/status")
        ? json({ auth_required: false, authenticated: true })
        : json({ error: "quant_unavailable", message: "量化模块未安装" }, 503),
    )));
    window.history.replaceState({}, "", "/quant");
    render(<QueryClientProvider client={new QueryClient()}><App /></QueryClientProvider>);
    expect(await screen.findByText("量化数据暂时无法加载")).toBeInTheDocument();
    expect(screen.getByText("量化模块未安装")).toBeInTheDocument();
  });
});
