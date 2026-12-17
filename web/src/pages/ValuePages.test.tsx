import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { LESSONS } from "../content/valueCourse";
import type { StudyState } from "../data/value";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function setup(path: string, state: StudyState) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ url, method, body });
    if (url.startsWith("/api/auth/status")) return Promise.resolve(json({ auth_required: false, authenticated: true }));
    if (url === "/api/value/state") return Promise.resolve(json(state));
    if (method === "PUT") return Promise.resolve(json({ ...(body as object), updated_at: "2026-12-17T12:00:00+08:00" }));
    return Promise.resolve(json({ error: "endpoint_not_found" }, 404));
  });
  vi.stubGlobal("fetch", fetchMock);
  window.history.replaceState({}, "", path);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><App /></QueryClientProvider>);
  return calls;
}

const empty: StudyState = { letter_years: [1977, 2025], letters: {}, lessons: {}, cards: [] };

describe("value investing pages", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("overview shows progress, next steps and every lesson", async () => {
    setup("/value", { ...empty, letters: { 1977: { status: "read" } }, lessons: { "how-to-study": { status: "done" } } });
    expect(await screen.findByText("1 / 49")).toBeInTheDocument();
    expect(screen.getByText(`1 / ${LESSONS.length}`)).toBeInTheDocument();
    const next = screen.getByRole("region", { name: "下一步" });
    expect(within(next).getByText(/Lesson 1: A Stock Is Part of a Business/)).toBeInTheDocument();
    expect(within(next).getByText("读 1978 年股东信").closest("a")).toHaveAttribute("href", "https://www.berkshirehathaway.com/letters/1978.html");
    expect(screen.getAllByText(/^LESSON \d$/)).toHaveLength(LESSONS.length);
  });

  it("lesson page links the original letters and saves answers", async () => {
    const calls = setup("/value/lessons/owner-earnings", empty);
    expect(await screen.findByRole("heading", { name: /Lesson 5 · Owner Earnings/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "1986 shareholder letter" })).toHaveAttribute("href", "https://www.berkshirehathaway.com/letters/1986.html");
    const user = userEvent.setup();
    const [first] = await screen.findAllByPlaceholderText("Answer in English…");
    await user.type(first!, "Cash that can be taken out");
    await user.click(screen.getByRole("button", { name: "保存回答" }));
    const put = calls.find((c) => c.method === "PUT");
    expect(put?.url).toBe("/api/value/lessons/owner-earnings");
    expect((put?.body as { answers: string[] }).answers[0]).toBe("Cash that can be taken out");
  });

  it("letters page saves a one-sentence summary and marks the letter read", async () => {
    const calls = setup("/value/letters", empty);
    expect(await screen.findByText("0 / 49 封")).toBeInTheDocument();
    const user = userEvent.setup();
    const [firstWrite] = await screen.findAllByRole("button", { name: "写摘要" });
    await user.click(firstWrite!);
    await user.type(screen.getByPlaceholderText("In English…"), "Insurance and textiles");
    await user.click(screen.getByRole("button", { name: "保存并标为读完" }));
    const put = calls.find((c) => c.method === "PUT");
    expect(put?.url).toBe("/api/value/letters/1977");
    expect(put?.body).toMatchObject({ summary: "Insurance and textiles", status: "read" });
  });

  it("calculator computes the fundamental coverage and the scenario verdicts", async () => {
    setup("/value/calculator", empty);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("名称"), "Demo");
    await user.type(screen.getByLabelText("代码 / 英文名（生成编号）"), "DEMO 1");
    await user.type(screen.getByLabelText("总市值（亿元）"), "1000");
    await user.type(screen.getByLabelText("1. 扣非净利润（最近一年）"), "50");
    expect(screen.getByText("50%")).toBeInTheDocument();
    expect(screen.getByText("demo-1")).toBeInTheDocument();
    await user.type(screen.getByLabelText("悲观 Bear 增速"), "0");
    await user.type(screen.getByLabelText("悲观 Bear 市盈率"), "10");
    await user.type(screen.getByLabelText("中性 Base 增速"), "12");
    await user.type(screen.getByLabelText("中性 Base 市盈率"), "20");
    expect(screen.getByText(/悲观情景会亏钱/)).toBeInTheDocument();
    expect(screen.getByText(/中性情景高于要求回报/)).toBeInTheDocument();
  });

  it("glossary filters in both languages", async () => {
    setup("/value/glossary", empty);
    const user = userEvent.setup();
    await user.type(await screen.findByPlaceholderText("搜索英文、中文或释义"), "护城河");
    expect(screen.getByText("moat")).toBeInTheDocument();
    expect(screen.queryByText("Mr. Market")).not.toBeInTheDocument();
  });
});
