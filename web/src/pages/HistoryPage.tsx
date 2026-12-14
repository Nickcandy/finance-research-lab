import { useQuery } from "@tanstack/react-query";
import { CalendarClock, Coins, History } from "lucide-react";
import { ErrorState, LoadingState } from "../components/PageState";
import { loadHistory, loadSchedule, loadUsage } from "../data/history";
import { formatDateTime, formatFullDate } from "../utils/format";

export function HistoryPage() {
  const history = useQuery({ queryKey: ["radar-history"], queryFn: loadHistory });
  const usage = useQuery({ queryKey: ["llm-usage"], queryFn: () => loadUsage(30) });
  const schedule = useQuery({ queryKey: ["schedule"], queryFn: loadSchedule });

  if (history.isPending) return <LoadingState />;
  if (history.isError) return <ErrorState message={history.error.message} onRetry={() => void history.refetch()} />;

  return (
    <div className="mx-auto max-w-5xl px-4 py-7 sm:px-7 lg:py-10">
      <p className="text-[11px] font-semibold tracking-[0.14em] text-brand">RUN HISTORY</p>
      <h1 className="mt-1 text-3xl font-semibold tracking-[-0.035em]">运行记录</h1>
      <p className="mt-2 text-sm text-ink-muted">每次成功生成的日报都会归档，可以回看当时的判断，用来复盘。</p>

      <div className="mt-6 grid gap-4 md:grid-cols-2">
        <section className="rounded-xl border border-line bg-surface p-5" aria-labelledby="schedule-heading">
          <h2 id="schedule-heading" className="flex items-center gap-2 text-sm font-semibold"><CalendarClock className="size-4 text-brand" />自动生成</h2>
          {schedule.data?.enabled ? (
            <p className="mt-3 text-sm text-ink">
              每天 {schedule.data.times.join("、")}（北京时间）{schedule.data.weekdays_only ? "，仅工作日" : ""}
              {schedule.data.next_run && <span className="mt-1 block text-xs text-ink-muted">下一次：{formatDateTime(schedule.data.next_run)}</span>}
            </p>
          ) : (
            <p className="mt-3 text-xs leading-5 text-ink-muted">未开启。启动服务时加 <code className="rounded bg-canvas px-1">--schedule 08:30,20:00</code> 即可定时生成。</p>
          )}
        </section>
        <section className="rounded-xl border border-line bg-surface p-5" aria-labelledby="usage-heading">
          <h2 id="usage-heading" className="flex items-center gap-2 text-sm font-semibold"><Coins className="size-4 text-brand" />近 30 天 LLM 花费</h2>
          {usage.isError && <p className="mt-3 text-xs text-risk">{usage.error.message}</p>}
          {usage.data && (
            <>
              <p className="mt-3 text-2xl font-semibold tabular-nums">¥{usage.data.total_cost_cny.toFixed(2)}</p>
              <p className="text-xs text-ink-muted">{usage.data.total_calls} 次调用 · 仅统计已知单价的模型</p>
              {usage.data.days.length > 0 && (
                <table className="mt-3 w-full text-xs">
                  <thead className="text-ink-muted"><tr><th className="py-1 text-left font-medium">日期</th><th className="text-right font-medium">调用</th><th className="text-right font-medium">Tokens</th><th className="text-right font-medium">费用</th></tr></thead>
                  <tbody className="tabular-nums">
                    {usage.data.days.slice(0, 7).map((day) => (
                      <tr key={day.date} className="border-t border-line">
                        <td className="py-1.5">{day.date}</td>
                        <td className="text-right">{day.call_count}{day.failed_calls > 0 && <span className="text-risk">（败 {day.failed_calls}）</span>}</td>
                        <td className="text-right">{(day.input_tokens + day.output_tokens).toLocaleString("zh-CN")}</td>
                        <td className="text-right">¥{day.cost_cny.toFixed(2)}{day.unpriced_calls > 0 && "*"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </>
          )}
        </section>
      </div>

      <section className="mt-6 space-y-3" aria-label="历史日报">
        <h2 className="flex items-center gap-2 text-sm font-semibold"><History className="size-4 text-brand" />历史日报</h2>
        {history.data.length === 0 && (
          <p className="rounded-xl border border-dashed border-line bg-surface p-8 text-center text-sm text-ink-muted">还没有归档的日报。生成一次日报后会出现在这里。</p>
        )}
        {history.data.map((entry, index) => (
          <a key={entry.run_id} href={index === 0 ? "/today" : `/history/${encodeURIComponent(entry.run_id)}`} className="block rounded-xl border border-line bg-surface p-4 transition hover:border-brand/30 sm:p-5">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <p className="font-semibold">{formatFullDate(entry.window_end)} <span className="text-xs font-normal text-ink-muted">生成于 {formatDateTime(entry.generated_at)}</span></p>
              {index === 0 && <span className="rounded-full bg-brand-soft px-2 py-0.5 text-[11px] font-semibold text-brand">最新</span>}
            </div>
            <p className="mt-2 text-xs text-ink-muted">
              {entry.total_event_count} 个事件 · 核心 {entry.core_event_count} · 重大 {entry.critical_event_count} · 观察池预警 {entry.alert_count}
              {entry.warning_count > 0 && <span className="text-warning"> · {entry.warning_count} 条数据说明</span>}
            </p>
            {entry.top_events.length > 0 && (
              <ul className="mt-2 space-y-0.5 text-xs text-ink">
                {entry.top_events.map((event) => <li key={event.id} className="truncate">· {event.title}</li>)}
              </ul>
            )}
          </a>
        ))}
      </section>
    </div>
  );
}
