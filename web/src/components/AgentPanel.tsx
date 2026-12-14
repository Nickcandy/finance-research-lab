import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, CheckCircle2, CircleAlert, Loader2, Send } from "lucide-react";
import { useState, type FormEvent } from "react";
import { listAgentRuns, loadAgentRun, startAgentRun, type AgentRun, type AgentStep } from "../data/agent";
import { MiniMarkdown } from "./MiniMarkdown";

const toolLabels: Record<string, string> = {
  resolve_stock: "查找股票",
  get_company_profile: "公司概况",
  get_technical_analysis: "技术面分析",
  get_announcements: "公司公告",
  get_financials: "财务数据",
  search_news: "搜索快讯",
  get_radar_view: "事件雷达",
  get_watchlist: "观察池",
};

export function AgentPanel({ symbol, name, suggestions }: { symbol?: string; name?: string; suggestions: string[] }) {
  const client = useQueryClient();
  const [question, setQuestion] = useState("");
  const [runId, setRunId] = useState<string | null>(null);
  const history = useQuery({ queryKey: ["agent-runs", symbol ?? ""], queryFn: () => listAgentRuns(symbol) });
  const run = useQuery({
    queryKey: ["agent-run", runId],
    queryFn: () => loadAgentRun(runId!),
    enabled: Boolean(runId),
    refetchInterval: (query) => (isActive(query.state.data) ? 1500 : false),
  });
  const ask = useMutation({
    mutationFn: (text: string) => startAgentRun(text, symbol),
    onSuccess: (created) => {
      setRunId(created.id);
      setQuestion("");
      void client.invalidateQueries({ queryKey: ["agent-runs"] });
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const text = question.trim();
    if (text && !ask.isPending) ask.mutate(text);
  };
  const busy = ask.isPending || isActive(run.data);

  return (
    <section className="mt-6 rounded-xl border border-line bg-surface p-5 sm:p-6" aria-labelledby="agent-title">
      <div className="flex items-center gap-2">
        <Bot className="size-4 text-brand" aria-hidden="true" />
        <h2 id="agent-title" className="text-sm font-semibold">研究助手</h2>
      </div>
      <p className="mt-1 text-xs text-ink-muted">
        {name ? `围绕 ${name} 提问，` : "输入公司名或代码提问，"}助手会自己决定查哪些数据（行情技术面、公告、财报、快讯、雷达），然后基于证据回答。
      </p>

      <form onSubmit={submit} className="mt-4 flex gap-2">
        <input
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          maxLength={500}
          placeholder={name ? `例如：${name} 最近为什么跌？` : "例如：中际旭创最近基本面和技术面怎么样？"}
          className="min-w-0 flex-1 rounded-lg border border-line bg-canvas px-3 py-2 text-sm outline-none focus:border-brand"
          aria-label="研究问题"
        />
        <button type="submit" disabled={busy || !question.trim()} className="inline-flex items-center gap-1.5 rounded-lg bg-brand px-4 text-sm font-semibold text-white disabled:opacity-50">
          {busy ? <Loader2 className="size-4 animate-spin" /> : <Send className="size-4" />}提问
        </button>
      </form>
      {!runId && (
        <div className="mt-3 flex flex-wrap gap-2">
          {suggestions.map((text) => (
            <button key={text} type="button" disabled={busy} onClick={() => ask.mutate(text)}
              className="rounded-full border border-line px-3 py-1 text-xs text-ink hover:border-brand/40 hover:text-brand">{text}</button>
          ))}
        </div>
      )}
      {ask.isError && <p className="mt-3 text-sm text-risk">{ask.error.message}</p>}

      {run.data && <RunView run={run.data} />}

      {history.data && history.data.length > 0 && (
        <details className="mt-5 text-sm">
          <summary className="cursor-pointer text-xs font-semibold text-ink-muted">之前的提问（{history.data.length}）</summary>
          <ul className="mt-2 space-y-1">
            {history.data.map((item) => (
              <li key={item.id}>
                <button type="button" onClick={() => setRunId(item.id)} className="text-left text-sm hover:text-brand hover:underline">
                  {item.question} <span className="text-xs text-ink-muted">{item.created_at.slice(5, 16).replace("T", " ")}{item.status === "failed" ? " · 失败" : ""}</span>
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

function RunView({ run }: { run: AgentRun }) {
  const tools = run.steps.filter((step) => step.type === "tool");
  return (
    <div className="mt-5 border-t border-line pt-4">
      <p className="text-sm font-semibold">{run.question}</p>
      <ol className="mt-3 space-y-1.5" aria-label="助手执行步骤">
        {tools.map((step, index) => <StepRow key={index} step={step} />)}
        {isActive(run) && (
          <li className="flex items-center gap-2 text-xs text-ink-muted"><Loader2 className="size-3.5 animate-spin" />{tools.length ? "思考下一步…" : "正在规划要查的数据…"}</li>
        )}
      </ol>
      {run.status === "failed" && <p className="mt-3 text-sm text-risk">研究失败：{run.error || "未知错误"}</p>}
      {run.answer && (
        <div className="mt-4 rounded-lg bg-canvas p-4">
          <MiniMarkdown text={run.answer} />
        </div>
      )}
      {run.usage && (
        <p className="mt-2 text-[11px] text-ink-muted">
          {run.usage.calls} 次模型调用 · {tools.length} 次工具调用 · 输入 {run.usage.input_tokens} / 输出 {run.usage.output_tokens} tokens · ¥{run.usage.cost_cny.toFixed(4)}
        </p>
      )}
      {run.answer && <p className="mt-1 text-[11px] text-ink-muted">AI 生成的研究摘要，可能有误；不构成投资建议，请以原始公告和数据为准。</p>}
    </div>
  );
}

function StepRow({ step }: { step: AgentStep }) {
  const args = step.arguments && Object.keys(step.arguments).length
    ? Object.values(step.arguments).map(String).join("，")
    : "";
  return (
    <li className="flex items-start gap-2 text-xs">
      {step.status === "success"
        ? <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-brand" />
        : <CircleAlert className="mt-0.5 size-3.5 shrink-0 text-risk" />}
      <span>
        <strong className="font-semibold">{toolLabels[step.name ?? ""] ?? step.name}</strong>
        {args && <span className="text-ink-muted">（{args}）</span>}
        <span className="text-ink-muted"> → {step.summary}</span>
        {step.elapsed_ms ? <span className="text-ink-muted"> · {(step.elapsed_ms / 1000).toFixed(1)}s</span> : null}
      </span>
    </li>
  );
}

function isActive(run: AgentRun | undefined) {
  return run?.status === "queued" || run?.status === "running";
}
