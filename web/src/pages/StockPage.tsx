import { useQuery } from "@tanstack/react-query";
import { loadTechnical } from "../data/technical";
import { ArrowLeft } from "lucide-react";
import { CandidateRow } from "../components/CandidateRow";
import { ImpactBadge } from "../components/ImpactBadge";
import { AgentPanel } from "../components/AgentPanel";
import { StockActions } from "../components/StockActions";
import { TechnicalPanel } from "../components/TechnicalPanel";
import { eventHref } from "../context/RunContext";
import { loadLatestRadar } from "../data/loadLatestRadar";
import { loadWatchlist } from "../data/watchlist";
import type { RadarCandidate, RadarSnapshot, ScoredRadarCandidate } from "../types/radar";
import { formatDateTime } from "../utils/format";

/** Everything the latest radar says about one stock, gathered across events. */
export function StockPage({ symbol }: { symbol: string }) {
  const radar = useQuery({ queryKey: ["daily-radar-latest"], queryFn: loadLatestRadar });
  const watchlist = useQuery({ queryKey: ["watchlist"], queryFn: loadWatchlist });

  const view = radar.data ? collect(radar.data, symbol) : null;
  const watched = watchlist.data?.find((item) => item.symbol === symbol);
  // shares the cache entry with TechnicalPanel, so this adds no extra request
  const technical = useQuery({ queryKey: ["technical", symbol], queryFn: () => loadTechnical(symbol), retry: false, staleTime: 10 * 60_000 });
  const name = view?.name || watched?.name || technical.data?.name || symbol;

  return (
    <div className="mx-auto max-w-5xl px-4 py-7 sm:px-7 lg:py-10">
      <a href="/watchlist" className="inline-flex items-center gap-1.5 text-sm font-semibold text-brand hover:underline"><ArrowLeft className="size-4" />观察池</a>
      <div className="mt-5 rounded-xl border border-line bg-surface p-5 sm:p-7">
        <p className="text-[11px] font-semibold tracking-[0.14em] text-brand">STOCK</p>
        <h1 className="mt-1 text-3xl font-semibold tracking-[-0.035em]">{name} <span className="text-base font-normal text-ink-muted">{symbol}</span></h1>
        {watched?.thesis && <p className="mt-3 text-sm leading-6 text-ink">关注逻辑：{watched.thesis}</p>}
        {watched?.risks && <p className="mt-1 text-sm leading-6 text-risk">已知风险：{watched.risks}</p>}
        <StockActions symbol={symbol} watchlistHit={Boolean(watched)} />
      </div>

      <TechnicalPanel symbol={symbol} />
      <AgentPanel
        symbol={symbol}
        name={name}
        suggestions={[
          `${name} 最近为什么涨跌？`,
          `${name} 技术面偏多还是偏空？压力位和止损参考在哪？`,
          `${name} 最近有哪些重要公告和财报变化？`,
        ]}
      />

      <h2 className="mt-8 text-sm font-semibold">事件雷达</h2>
      {radar.isPending ? (
        <p className="mt-3 text-sm text-ink-muted">正在读取日报…</p>
      ) : !view || (view.candidates.length === 0 && view.mentions.length === 0) ? (
        <p className="mt-3 rounded-xl border border-dashed border-line bg-surface p-8 text-center text-sm text-ink-muted">
          {radar.isError || !radar.data ? "暂时没有可用的日报。" : "最新日报里没有和这只股票相关的事件。"}
        </p>
      ) : (
        <>
          {view.alerts.length > 0 && (
            <section className="mt-6 rounded-xl border border-risk/20 bg-risk-soft p-5">
              <h2 className="text-sm font-semibold text-risk">风险预警</h2>
              {view.alerts.map((alert) => (
                <a key={alert.id} href={eventHref(alert.event_id, "latest")} className="mt-3 block text-sm hover:underline">
                  {alert.event_title}
                  <span className="ml-2 inline-flex gap-1 align-middle"><ImpactBadge kind="score" value={alert.impact_score} /></span>
                </a>
              ))}
            </section>
          )}

          {view.candidates.length > 0 && (
            <section className="mt-6 rounded-xl border border-line bg-surface px-4" aria-labelledby="stock-impacts">
              <div className="border-b border-line py-4">
                <h2 id="stock-impacts" className="text-sm font-semibold">影响评估（{view.candidates.length}）</h2>
                <p className="mt-1 text-xs text-ink-muted">同一只股票在不同事件下的影响方向、强度与周期。</p>
              </div>
              {view.candidates.map((candidate, index) => <CandidateRow key={`${candidate.event_ids.join(",")}-${index}`} candidate={candidate} />)}
            </section>
          )}

          <section className="mt-6 space-y-3" aria-labelledby="stock-events">
            <h2 id="stock-events" className="text-sm font-semibold">相关事件（{view.mentions.length}）</h2>
            {view.mentions.map((mention) => (
              <a key={mention.id} href={eventHref(mention.id, "latest")} className="block rounded-xl border border-line bg-surface p-4 hover:border-brand/30">
                <p className="text-sm font-semibold">{mention.title}</p>
                <p className="mt-1 text-xs text-ink-muted">{formatDateTime(mention.published)} · {mention.relation}</p>
                {mention.reasoning && <p className="mt-2 text-xs leading-5 text-ink">{mention.reasoning}</p>}
              </a>
            ))}
          </section>
        </>
      )}
    </div>
  );
}

const relationLabels: Record<string, string> = {
  explicit_company: "新闻点名公司",
  explicit_symbol: "新闻点名代码",
  value_chain: "产业链关联",
  theme_only: "仅主题关联",
  unverified: "待核验",
};

function collect(radar: RadarSnapshot, symbol: string) {
  const candidates: Array<RadarCandidate | ScoredRadarCandidate> = [];
  const seen = new Set<string>();
  for (const event of radar.events) {
    for (const candidate of event.candidates) {
      if (candidate.symbol !== symbol) continue;
      const key = candidate.event_ids.join(",") || event.id;
      if (seen.has(key)) continue;
      seen.add(key);
      candidates.push({ ...candidate, event_ids: candidate.event_ids.length ? candidate.event_ids : [event.id], event_titles: candidate.event_titles ?? [event.title] });
    }
  }
  const mentions = radar.all_events.flatMap((event) => (event.related_stocks ?? [])
    .filter((stock) => stock.symbol === symbol)
    .map((stock) => ({
      id: event.id,
      title: event.title,
      published: event.latest_published_at,
      relation: relationLabels[stock.relation_type] ?? stock.relation_type,
      reasoning: stock.reasoning,
      name: stock.name,
    })));
  const name = candidates[0]?.name ?? mentions[0]?.name ?? "";
  return {
    name,
    candidates,
    mentions,
    alerts: radar.alerts.filter((alert) => alert.symbol === symbol),
  };
}
