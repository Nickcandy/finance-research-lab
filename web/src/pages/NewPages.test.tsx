import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import fixture from "../fixtures/daily-radar.json";

function renderApp(path: string) {
  window.history.replaceState({}, "", path);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
}

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function routedFetch(routes: Record<string, () => Response>) {
  return vi.fn((input: RequestInfo | URL) => {
    const url = String(input);
    const key = Object.keys(routes).find((prefix) => url.startsWith(prefix));
    return Promise.resolve(key ? routes[key]!() : json({ error: "endpoint_not_found" }, 404));
  });
}

const openAuth = () => json({ auth_required: false, authenticated: true });

describe("new pages", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("shows the login form when the server requires a password", async () => {
    const fetchMock = routedFetch({
      "/api/auth/status": () => json({ auth_required: true, authenticated: false }),
      "/api/auth/login": () => json({ message: "密码不正确" }, 401),
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderApp("/today");

    await user.type(await screen.findByPlaceholderText("访问密码"), "wrong");
    await user.click(screen.getByRole("button", { name: "登录" }));

    expect(await screen.findByText("密码不正确")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalledWith("/api/radars/latest", expect.anything());
  });

  it("lists archived radars with LLM cost and schedule", async () => {
    vi.stubGlobal("fetch", routedFetch({
      "/api/auth/status": openAuth,
      "/api/radars/history": () => json({ items: [
        { run_id: "20260717T120000+0800", generated_at: "2026-07-17T12:00:00+08:00", window_start: "2026-07-16T12:00:00+08:00", window_end: "2026-07-17T12:00:00+08:00", warning_count: 0, total_event_count: 40, core_event_count: 5, critical_event_count: 1, high_event_count: 2, alert_count: 0, research_candidate_count: 3, top_events: [{ id: "evt_1", title: "今天的事件" }] },
        { run_id: "20260716T120000+0800", generated_at: "2026-07-16T12:00:00+08:00", window_start: "2026-07-15T12:00:00+08:00", window_end: "2026-07-16T12:00:00+08:00", warning_count: 2, total_event_count: 30, core_event_count: 4, critical_event_count: 0, high_event_count: 1, alert_count: 1, research_candidate_count: 2, top_events: [] },
      ] }),
      "/api/usage": () => json({ days: [{ date: "2026-07-17", call_count: 12, input_tokens: 1000, output_tokens: 500, cost_cny: 1.25, unpriced_calls: 0, failed_calls: 1 }], total_cost_cny: 1.25, total_calls: 12 }),
      "/api/schedule": () => json({ enabled: true, times: ["08:30", "20:00"], weekdays_only: false, next_run: "2026-07-17T20:00:00+08:00" }),
    }));
    renderApp("/history");

    expect(await screen.findByRole("heading", { name: "运行记录" })).toBeInTheDocument();
    expect((await screen.findAllByText("¥1.25")).length).toBeGreaterThan(0);
    expect(await screen.findByText(/每天 08:30、20:00/)).toBeInTheDocument();
    expect(screen.getByText("· 今天的事件")).toBeInTheDocument();
    const older = screen.getByText(/2 条数据说明/).closest("a");
    expect(older).toHaveAttribute("href", "/history/20260716T120000%2B0800");
  });

  it("renders an archived radar read-only with links that stay in that run", async () => {
    const fetchMock = routedFetch({
      "/api/auth/status": openAuth,
      "/api/radars/history/": () => json(fixture),
    });
    vi.stubGlobal("fetch", fetchMock);
    renderApp("/history/20260716T153400%2B0800");

    expect(await screen.findByText("HISTORY · 只读")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /生成|更新/ })).not.toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith("/api/radars/history/20260716T153400%2B0800", expect.anything());
    const eventLink = screen.getAllByRole("link").find((link) => link.getAttribute("href")?.startsWith("/events/evt_"));
    expect(eventLink?.getAttribute("href")).toContain("?run=20260716T153400%2B0800");
  });

  it("gathers one stock's impacts across the latest radar", async () => {
    vi.stubGlobal("fetch", routedFetch({
      "/api/auth/status": openAuth,
      "/api/radars/latest": () => json(fixture),
      "/api/watchlist": () => json({ items: [] }),
    }));
    renderApp("/stocks/688365.SH");

    expect(await screen.findByRole("heading", { name: /光云科技/ })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: /影响评估/ })).toBeInTheDocument();
  });

  it("shows technical levels, setup statistics with sample size, and the disclaimer", async () => {
    const bars = Array.from({ length: 30 }, (_, i) => ({
      date: `2026-06-${String(i + 1).padStart(2, "0")}`, open: 10 + i * 0.1, high: 10.3 + i * 0.1, low: 9.8 + i * 0.1,
      close: 10.1 + i * 0.1, volume: 1000, ma20: i >= 19 ? 11 : null, ma60: null,
    }));
    vi.stubGlobal("fetch", routedFetch({
      "/api/auth/status": openAuth,
      "/api/radars/latest": () => json({ error: "radar_not_found", message: "none" }, 404),
      "/api/watchlist": () => json({ items: [] }),
      "/api/agent/runs": () => json({ items: [] }),
      "/api/stocks/300308.SZ/technical": () => json({
        symbol: "300308.SZ", as_of: "2026-07-17", close: 13, pct_chg: 1.2, returns: { "5d": 3.1 },
        indicators: { ma5: 12.8, ma20: 11, ma60: null, rsi14: 72, macd_hist: 0.1, atr14: 0.4, atr_pct: 3.1, volume_ratio: 1.1, boll_upper: 13.5, boll_mid: 11, boll_lower: 9, dif: 0.2 },
        trend: { state: "up", label: "多头排列", reason: "MA5>MA10>MA20>MA60" },
        signals: [{ bias: "bearish", name: "RSI 超买", detail: "RSI14=72" }],
        bias: { bullish_count: 0, bearish_count: 1, label: "偏空" },
        supports: [{ price: 12.1, touches: 3, last_touched: "2026-07-01", distance_pct: -6.9 }],
        resistances: [{ price: 13.6, touches: 2, last_touched: "2026-06-20", distance_pct: 4.6 }],
        stops: {
          long: { atr_stop: 12.2, level_stop: 11.9, reference_stop: 12.2, stop_distance_pct: -6.15, first_target: 13.6, reward_risk: 0.75, note: "n" },
          short: { atr_stop: 13.8, level_stop: 13.8, reference_stop: 13.8, stop_distance_pct: 6.15, first_target: 12.1, reward_risk: 1.13, note: "n" },
        },
        similar_setups: {
          available: true, condition: "收盘在 MA20 上方", matched_days: 7,
          forward_returns: { "5d": { samples: 7, up_probability: 57.1, mean: 1.2, median: 0.8, worst: -5, best: 9 } },
          bracket: { long_win_rate: 60, short_win_rate: 40, resolved: 5, timeouts: 2 }, low_sample: true, method: "m",
        },
        chart: bars,
        disclaimer: "不构成买卖建议",
      }),
    }));
    renderApp("/stocks/300308.SZ");

    expect(await screen.findByText("多头排列")).toBeInTheDocument();
    expect(screen.getByText("13.60")).toBeInTheDocument();
    expect(screen.getByText("RSI 超买")).toBeInTheDocument();
    expect(screen.getByText(/样本不足 20 个/)).toBeInTheDocument();
    expect(screen.getByText("不构成买卖建议")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "近期日线走势与关键价位" })).toBeInTheDocument();
    expect(await screen.findByText("暂时没有可用的日报。")).toBeInTheDocument();
  });

  it("asks the research agent and renders its tool trace and answer", async () => {
    let polls = 0;
    const finished = {
      id: "20260717T120000-abc123", question: "怎么样", symbol: "", status: "succeeded", created_at: "2026-07-17T12:00:00+08:00", updated_at: "",
      steps: [{ type: "tool", turn: 1, name: "get_technical_analysis", arguments: { symbol: "300308.SZ" }, status: "success", summary: "收盘 13，多头排列", elapsed_ms: 300 }, { type: "answer", turn: 2 }],
      answer: "## 结论摘要\n**偏强**，但 <script>alert(1)</script> 不应执行", error: "",
      usage: { calls: 2, input_tokens: 900, output_tokens: 300, cost_cny: 0.0021 },
    };
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.startsWith("/api/auth/status")) return Promise.resolve(openAuth());
      if (url === "/api/agent/runs" && init?.method === "POST") return Promise.resolve(json({ ...finished, status: "queued", steps: [], answer: "" }, 202));
      if (url.startsWith("/api/agent/runs/")) {
        polls += 1;
        return Promise.resolve(json(polls === 1 ? { ...finished, status: "running", answer: "", usage: null } : finished));
      }
      if (url.startsWith("/api/agent/runs")) return Promise.resolve(json({ items: [] }));
      return Promise.resolve(json({}, 404));
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderApp("/research");

    await user.type(await screen.findByLabelText("研究问题"), "中际旭创怎么样");
    await user.click(screen.getByRole("button", { name: "提问" }));

    expect(await screen.findByText("技术面分析")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "结论摘要" }, { timeout: 4000 })).toBeInTheDocument();
    expect(screen.getByText("偏强").tagName).toBe("STRONG");
    expect(document.querySelector("script")).toBeNull();
    expect(screen.getByText(/2 次模型调用/)).toBeInTheDocument();
    const body = JSON.parse(String(fetchMock.mock.calls.find(([, init]) => init?.method === "POST")?.[1]?.body));
    expect(body).toEqual({ question: "中际旭创怎么样" });
  });
});
