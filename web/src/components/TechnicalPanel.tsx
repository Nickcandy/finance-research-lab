import { useQuery } from "@tanstack/react-query";
import { loadTechnical, type ReturnDistribution, type StopPlan, type TechnicalAnalysis } from "../data/technical";
import { PriceChart } from "./PriceChart";

const trendTone: Record<string, string> = {
  up: "bg-risk-soft text-risk",
  down: "bg-brand-soft text-brand",
  range: "bg-surface-muted text-ink",
  unknown: "bg-surface-muted text-ink-muted",
};

export function TechnicalPanel({ symbol }: { symbol: string }) {
  const query = useQuery({ queryKey: ["technical", symbol], queryFn: () => loadTechnical(symbol), retry: false, staleTime: 10 * 60_000 });

  return (
    <section className="mt-6 rounded-xl border border-line bg-surface p-5 sm:p-6" aria-labelledby="technical-title">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h2 id="technical-title" className="text-sm font-semibold">技术面</h2>
        {query.data && <p className="text-xs text-ink-muted">截至 {query.data.as_of} 收盘 · 前复权日线</p>}
      </div>
      {query.isPending && <p className="mt-4 text-sm text-ink-muted">正在获取行情并计算指标…</p>}
      {query.isError && (
        <div className="mt-4 text-sm text-risk">
          {query.error.message}
          <button type="button" onClick={() => void query.refetch()} className="ml-3 font-semibold text-brand hover:underline">重试</button>
        </div>
      )}
      {query.data && <TechnicalBody data={query.data} />}
    </section>
  );
}

function TechnicalBody({ data }: { data: TechnicalAnalysis }) {
  const ind = data.indicators;
  return (
    <>
      <div className="mt-4 flex flex-wrap items-center gap-2 text-sm">
        <span className="text-2xl font-semibold tabular-nums">{data.close.toFixed(2)}</span>
        <Pct value={data.pct_chg} />
        <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${trendTone[data.trend.state]}`}>{data.trend.label}</span>
        <span className="rounded-full bg-surface-muted px-2.5 py-0.5 text-xs font-semibold">信号{data.bias.label} · 多 {data.bias.bullish_count} / 空 {data.bias.bearish_count}</span>
        <span className="text-xs text-ink-muted">{data.trend.reason}</span>
      </div>
      <p className="mt-2 text-xs text-ink-muted">
        {Object.entries(data.returns).map(([key, value]) => <span key={key} className="mr-3">近 {key.replace("d", " 日")} <Pct value={value} /></span>)}
      </p>

      <div className="mt-4 overflow-hidden rounded-lg border border-line">
        <PriceChart bars={data.chart} supports={data.supports} resistances={data.resistances}
          stops={{ long: data.stops.long.reference_stop, short: data.stops.short.reference_stop }} />
        <p className="border-t border-line px-3 py-1.5 text-[11px] text-ink-muted">
          <span className="mr-3 text-warning">— MA20</span>
          <span className="mr-3 text-info">— MA60</span>
          <span className="mr-3 text-brand">- - 支撑</span>
          <span className="mr-3 text-risk">- - 压力</span>
          红涨绿跌
        </p>
      </div>

      {data.signals.length > 0 && (
        <ul className="mt-4 space-y-1.5">
          {data.signals.map((signal) => (
            <li key={signal.name} className="flex gap-2 text-sm">
              <span className={`shrink-0 rounded px-1.5 text-xs font-semibold leading-5 ${signal.bias === "bullish" ? "bg-risk-soft text-risk" : "bg-brand-soft text-brand"}`}>{signal.bias === "bullish" ? "利多" : "利空"}</span>
              <span><strong className="font-semibold">{signal.name}</strong> <span className="text-ink-muted">{signal.detail}</span></span>
            </li>
          ))}
        </ul>
      )}

      <div className="mt-5 grid gap-4 md:grid-cols-2">
        <Levels title="压力位（上方）" levels={data.resistances} tone="text-risk" />
        <Levels title="支撑位（下方）" levels={data.supports} tone="text-brand" />
      </div>

      <div className="mt-5 grid gap-4 md:grid-cols-2">
        <Stop title="偏多情景" plan={data.stops.long} />
        <Stop title="偏空情景" plan={data.stops.short} />
      </div>

      <dl className="mt-5 grid grid-cols-3 gap-x-4 gap-y-2 text-xs sm:grid-cols-6">
        {[
          ["MA5", ind.ma5], ["MA20", ind.ma20], ["MA60", ind.ma60],
          ["RSI14", ind.rsi14], ["MACD 柱", ind.macd_hist], ["ATR14", ind.atr14],
          ["ATR%", ind.atr_pct], ["量比", ind.volume_ratio], ["布林上轨", ind.boll_upper],
          ["布林中轨", ind.boll_mid], ["布林下轨", ind.boll_lower], ["DIF", ind.dif],
        ].map(([label, value]) => (
          <div key={label as string}>
            <dt className="text-ink-muted">{label}</dt>
            <dd className="font-semibold tabular-nums">{value == null ? "—" : Number(value).toFixed(2)}</dd>
          </div>
        ))}
      </dl>

      <SimilarSetups data={data} />
      <p className="mt-4 rounded-lg bg-surface-muted px-3 py-2 text-xs leading-5 text-ink-muted">{data.disclaimer}</p>
    </>
  );
}

function Levels({ title, levels, tone }: { title: string; levels: TechnicalAnalysis["supports"]; tone: string }) {
  return (
    <div>
      <h3 className="text-xs font-semibold text-ink-muted">{title}</h3>
      {levels.length === 0 ? <p className="mt-2 text-sm text-ink-muted">近一年内没有明显价位</p> : (
        <ul className="mt-2 space-y-1 text-sm">
          {levels.map((level) => (
            <li key={level.price} className="flex items-baseline gap-2">
              <span className={`font-semibold tabular-nums ${tone}`}>{level.price.toFixed(2)}</span>
              <span className="text-xs text-ink-muted"><Pct value={level.distance_pct} /> · 触及 {level.touches} 次 · 最近 {level.last_touched}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Stop({ title, plan }: { title: string; plan: StopPlan }) {
  return (
    <div className="rounded-lg border border-line p-3">
      <h3 className="text-xs font-semibold text-ink-muted">{title} · 参考止损</h3>
      <p className="mt-1 text-lg font-semibold tabular-nums">{plan.reference_stop.toFixed(2)} <span className="text-xs font-normal"><Pct value={plan.stop_distance_pct} /></span></p>
      <p className="mt-1 text-xs text-ink-muted">
        2×ATR：{plan.atr_stop.toFixed(2)}{plan.level_stop != null && ` · 价位止损：${plan.level_stop.toFixed(2)}`}
        {plan.first_target != null && ` · 第一目标 ${plan.first_target.toFixed(2)}`}
        {plan.reward_risk != null && ` · 盈亏比 ${plan.reward_risk}`}
      </p>
      <p className="mt-1 text-[11px] text-ink-muted">{plan.note}</p>
    </div>
  );
}

function SimilarSetups({ data }: { data: TechnicalAnalysis }) {
  const stats = data.similar_setups;
  if (!stats.available) return <p className="mt-5 text-sm text-ink-muted">{stats.reason}</p>;
  return (
    <div className="mt-6">
      <h3 className="text-sm font-semibold">历史相似形态统计</h3>
      <p className="mt-1 text-xs leading-5 text-ink-muted">今日状态：{stats.condition}。本股历史上出现 {stats.matched_days} 次。</p>
      {stats.low_sample && <p className="mt-2 rounded bg-warning-soft px-2 py-1 text-xs text-warning">样本不足 20 个，下面的比例波动很大，仅供参考。</p>}
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[480px] text-left text-xs tabular-nums">
          <thead className="text-ink-muted">
            <tr><th className="py-1 font-medium">之后</th><th className="font-medium">样本</th><th className="font-medium">上涨概率</th><th className="font-medium">平均</th><th className="font-medium">中位数</th><th className="font-medium">最差</th><th className="font-medium">最好</th></tr>
          </thead>
          <tbody>
            {Object.entries(stats.forward_returns).map(([key, d]) => <DistributionRow key={key} label={key.replace("d", " 日")} d={d} />)}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs">
        ±2ATR 区间测试（{stats.bracket.resolved} 次有结果，{stats.bracket.timeouts} 次 20 日内未触及）：
        先到上沿 <strong>{fmtRate(stats.bracket.long_win_rate)}</strong>，先到下沿 <strong>{fmtRate(stats.bracket.short_win_rate)}</strong>
      </p>
      <p className="mt-1 text-[11px] leading-5 text-ink-muted">{stats.method}</p>
    </div>
  );
}

function DistributionRow({ label, d }: { label: string; d: ReturnDistribution }) {
  return (
    <tr className="border-t border-line">
      <td className="py-1.5">{label}</td>
      <td>{d.samples}</td>
      <td>{fmtRate(d.up_probability)}</td>
      <td><Pct value={d.mean} /></td>
      <td><Pct value={d.median} /></td>
      <td><Pct value={d.worst} /></td>
      <td><Pct value={d.best} /></td>
    </tr>
  );
}

function fmtRate(value: number | null) {
  return value == null ? "—" : `${value.toFixed(0)}%`;
}

function Pct({ value }: { value: number | null | undefined }) {
  if (value == null) return <span className="text-ink-muted">—</span>;
  const tone = value > 0 ? "text-risk" : value < 0 ? "text-brand" : "text-ink-muted";
  return <span className={`tabular-nums ${tone}`}>{value > 0 ? "+" : ""}{value.toFixed(2)}%</span>;
}
