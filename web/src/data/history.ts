export interface HistoryEntry {
  run_id: string;
  generated_at: string;
  window_start: string;
  window_end: string;
  warning_count: number;
  total_event_count: number;
  core_event_count: number;
  critical_event_count: number;
  high_event_count: number;
  alert_count: number;
  research_candidate_count: number;
  top_events: Array<{ id: string; title: string }>;
}

export interface UsageDay {
  date: string;
  call_count: number;
  input_tokens: number;
  output_tokens: number;
  cost_cny: number;
  unpriced_calls: number;
  failed_calls: number;
}

export interface UsageReport {
  days: UsageDay[];
  total_cost_cny: number;
  total_calls: number;
}

export interface ScheduleState {
  enabled: boolean;
  times: string[];
  weekdays_only?: boolean;
  next_run: string | null;
}

export async function loadHistory(): Promise<HistoryEntry[]> {
  const payload = await getJson<{ items: HistoryEntry[] }>("/api/radars/history");
  return payload.items;
}

export function loadUsage(days = 30): Promise<UsageReport> {
  return getJson<UsageReport>(`/api/usage?days=${days}`);
}

export function loadSchedule(): Promise<ScheduleState> {
  return getJson<ScheduleState>("/api/schedule");
}

async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url, { headers: { Accept: "application/json" }, cache: "no-store" });
  if (!response.ok) {
    let message = `请求失败（HTTP ${response.status}）`;
    try {
      const payload = (await response.json()) as { message?: string };
      if (payload.message) message = payload.message;
    } catch {
      // keep the generic message
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}
