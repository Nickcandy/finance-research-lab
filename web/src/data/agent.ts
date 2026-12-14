export interface AgentStep {
  type: "tool" | "thought" | "answer";
  turn: number;
  name?: string;
  arguments?: Record<string, unknown>;
  status?: "success" | "error" | "skipped";
  summary?: string;
  elapsed_ms?: number;
  text?: string;
}

export interface AgentRun {
  id: string;
  question: string;
  symbol: string;
  status: "queued" | "running" | "succeeded" | "failed";
  created_at: string;
  updated_at: string;
  steps: AgentStep[];
  answer: string;
  error: string;
  usage: { calls: number; input_tokens: number; output_tokens: number; cost_cny: number } | null;
}

export type AgentRunSummary = Pick<AgentRun, "id" | "question" | "symbol" | "status" | "created_at">;

export async function startAgentRun(question: string, symbol?: string): Promise<AgentRun> {
  const response = await fetch("/api/agent/runs", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(symbol ? { question, symbol } : { question }),
  });
  return readJson<AgentRun>(response, "提问失败");
}

export async function loadAgentRun(id: string): Promise<AgentRun> {
  const response = await fetch(`/api/agent/runs/${id}`, { cache: "no-store" });
  return readJson<AgentRun>(response, "读取研究进度失败");
}

export async function listAgentRuns(symbol?: string): Promise<AgentRunSummary[]> {
  const query = symbol ? `?symbol=${encodeURIComponent(symbol)}` : "";
  const response = await fetch(`/api/agent/runs${query}`, { cache: "no-store" });
  const payload = await readJson<{ items: AgentRunSummary[] }>(response, "读取历史提问失败");
  return payload.items;
}

async function readJson<T>(response: Response, fallback: string): Promise<T> {
  if (!response.ok) {
    const payload = (await response.json().catch(() => ({}))) as { message?: string };
    throw new Error(payload.message || `${fallback}（HTTP ${response.status}）`);
  }
  return response.json() as Promise<T>;
}
