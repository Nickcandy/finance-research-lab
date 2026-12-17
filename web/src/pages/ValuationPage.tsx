import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Save, Trash2 } from "lucide-react";
import { useState } from "react";
import { ValueHeader } from "../components/ValueNav";
import { deleteCard, emptyCard, loadStudy, saveCard, type ScenarioCard, type ValuationCard } from "../data/value";
import { num, pct } from "../utils/quantFormat";
import { breakdown, scenario, slugify } from "../utils/valuation";

const TEN_YEAR_QUESTIONS = [
  "Ten years from now, will people still want what it sells? 十年后它卖的东西还有人要吗？",
  "Is the moat getting wider or narrower? 护城河在变宽还是变窄？",
  "Can it reinvest its earnings at good returns? 赚的钱能以不错的回报再投进去吗？",
  "How does management use the cash? 管理层怎么用钱（分红、回购、扩产、并购）？",
  "What is the one thing most likely to kill it? 最可能让它完蛋的一件事？",
];

const SCENARIO_LABELS: Record<keyof ValuationCard["scenarios"], string> = { bear: "悲观 Bear", base: "中性 Base", bull: "乐观 Bull" };

function selectedCardId() {
  return new URLSearchParams(window.location.search).get("card");
}

function setCardInUrl(id: string | null) {
  const url = new URL(window.location.href);
  if (id) url.searchParams.set("card", id);
  else url.searchParams.delete("card");
  window.history.replaceState({}, "", url);
}

/** Buy-side breakdown (how much of the price is paid for today's earnings) and ten-year scenarios. */
export function ValuationPage() {
  const study = useQuery({ queryKey: ["value-study"], queryFn: loadStudy, retry: false });
  const [selected, setSelected] = useState<string | null>(selectedCardId);
  const cards = study.data?.cards ?? [];
  const current = cards.find((c) => c.id === selected);

  const choose = (id: string | null) => {
    setSelected(id);
    setCardInUrl(id);
  };

  return (
    <div className="mx-auto max-w-6xl px-4 py-7 sm:px-7 lg:py-10">
      <ValueHeader title="估值计算器" subtitle="对应第 5、6 课：先算“我付的钱里有多少是为今天已经能赚的钱付的”，再用三种十年情景检查安全边际。数字都用同一个单位（默认亿元），并写清楚来源。" />
      {study.isError && <p className="mt-6 text-sm text-risk">{study.error.message}</p>}
      <div className="mt-6 grid gap-5 lg:grid-cols-[220px_minmax(0,1fr)]">
        <aside aria-label="已保存的卡片">
          <button type="button" onClick={() => choose(null)}
            className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold ${selected ? "text-brand hover:bg-brand-soft" : "bg-brand text-white"}`}>
            <Plus className="size-4" />新卡片
          </button>
          <div className="mt-2 space-y-1">
            {cards.map((card) => {
              const result = breakdown(card);
              return (
                <button key={card.id} type="button" onClick={() => choose(card.id)}
                  className={`block w-full rounded-lg px-3 py-2 text-left text-sm ${selected === card.id ? "bg-brand-soft font-semibold text-brand" : "hover:bg-surface"}`}>
                  {card.name}
                  <span className="block text-xs font-normal text-ink-muted">{card.asOf} · 覆盖 {result ? pct(result.coverage, 0) : "—"}</span>
                </button>
              );
            })}
            {study.data && cards.length === 0 && <p className="px-3 py-2 text-xs text-ink-muted">还没有保存的卡片。</p>}
          </div>
        </aside>
        {study.isPending ? <p className="text-sm text-ink-muted">正在读取…</p> : (
          <CardEditor key={current?.id ?? "new"} initial={current ?? emptyCard()} isNew={!current}
            onSaved={(id) => choose(id)} onDeleted={() => choose(null)} existingIds={cards.map((c) => c.id)} />
        )}
      </div>
    </div>
  );
}

function CardEditor({ initial, isNew, onSaved, onDeleted, existingIds }: {
  initial: ValuationCard;
  isNew: boolean;
  onSaved: (id: string) => void;
  onDeleted: () => void;
  existingIds: string[];
}) {
  const client = useQueryClient();
  const [card, setCard] = useState<ValuationCard>(initial);
  const set = <K extends keyof ValuationCard>(key: K, value: ValuationCard[K]) => setCard((c) => ({ ...c, [key]: value }));
  const setScenario = (key: keyof ValuationCard["scenarios"], patch: Partial<ScenarioCard>) =>
    setCard((c) => ({ ...c, scenarios: { ...c.scenarios, [key]: { ...c.scenarios[key], ...patch } } }));

  const id = card.id || slugify(card.symbol || "") || slugify(card.name);
  const idError = !id ? "填一个代码或英文名，用来生成卡片编号" : isNew && existingIds.includes(id) ? `已有编号为 ${id} 的卡片` : null;

  const save = useMutation({
    mutationFn: () => saveCard({ ...card, id }),
    onSuccess: async (saved) => { await client.invalidateQueries({ queryKey: ["value-study"] }); onSaved(saved.id); },
  });
  const remove = useMutation({
    mutationFn: () => deleteCard(card.id),
    onSuccess: async () => { await client.invalidateQueries({ queryKey: ["value-study"] }); onDeleted(); },
  });

  const result = breakdown(card);
  const todayPe = result?.normalisedPe ?? null;
  const required = (card.requiredReturn ?? 10) / 100;
  const scenarios = (Object.keys(SCENARIO_LABELS) as (keyof ValuationCard["scenarios"])[]).map((key) => ({
    key,
    input: card.scenarios[key],
    result: scenario(todayPe, card.dividendYield, card.scenarios[key]),
  }));
  const bear = scenarios[0]!.result;
  const base = scenarios[1]!.result;
  const unit = card.unit || "亿元";

  return (
    <div className="min-w-0 space-y-5">
      <section className="rounded-xl border border-line bg-surface p-5">
        <h2 className="text-sm font-semibold">标的</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          <TextField label="名称" value={card.name} onChange={(v) => set("name", v)} placeholder="例：药明康德" />
          <TextField label="代码 / 英文名（生成编号）" value={card.symbol ?? ""} onChange={(v) => set("symbol", v)} placeholder="603259 或 WuXi AppTec" disabled={!isNew} />
          <TextField label="日期" value={card.asOf ?? ""} onChange={(v) => set("asOf", v)} type="date" />
          <TextField label="单位" value={card.unit ?? ""} onChange={(v) => set("unit", v)} placeholder="亿元" />
          <NumberField label="股价（可选）" value={card.price ?? null} onChange={(v) => set("price", v)} />
          <NumberField label={`总市值（${unit}）`} value={card.marketCap} onChange={(v) => set("marketCap", v)} />
        </div>
        <p className="mt-2 text-xs text-ink-muted">卡片编号：<code>{id || "—"}</code>{idError && <span className="ml-2 text-risk">{idError}</span>}</p>
      </section>

      <section className="rounded-xl border border-line bg-surface p-5" aria-labelledby="breakdown-title">
        <h2 id="breakdown-title" className="text-sm font-semibold">A. 买入拆解：我的钱有多少投在基本面上</h2>
        <div className="mt-3 grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(280px,0.8fr)]">
          <div className="grid gap-3 sm:grid-cols-2">
            <NumberField label="1. 扣非净利润（最近一年）" value={card.netProfit} onChange={(v) => set("netProfit", v)} />
            <NumberField label="2. 剔除一次性 / 投资收益" value={card.oneOff} onChange={(v) => set("oneOff", v)} hint="例：参股公司的投资收益" />
            <NumberField label="3. 折旧摊销" value={card.depreciation} onChange={(v) => set("depreciation", v)} hint="现金流量表" />
            <NumberField label="4. 维持性资本开支（估）" value={card.maintenanceCapex} onChange={(v) => set("maintenanceCapex", v)} hint="说不清就填全部资本开支" />
            <NumberField label="5. 要求回报率（%）" value={card.requiredReturn} onChange={(v) => set("requiredReturn", v)} hint="机会成本，默认 10%" />
            <NumberField label="6. 净现金（现金 − 有息负债）" value={card.netCash} onChange={(v) => set("netCash", v)} hint="净负债填负数" />
            <label className="text-xs text-ink-muted sm:col-span-2">
              数字来源（年报第几页、日期）
              <textarea value={card.sources ?? ""} onChange={(e) => set("sources", e.target.value)} rows={2}
                className="mt-1 block w-full rounded-lg border border-line px-3 py-2 text-sm text-ink outline-none focus:border-brand" />
            </label>
          </div>
          <BreakdownResult card={card} unit={unit} />
        </div>
      </section>

      <section className="rounded-xl border border-line bg-surface p-5" aria-labelledby="scenario-title">
        <h2 id="scenario-title" className="text-sm font-semibold">C. 十年情景</h2>
        <p className="mt-1 text-xs text-ink-muted">年化回报 ≈ 盈利增速 + 估值变化（摊到每年）+ 分红收益率；今天的市盈率用正常化所有者盈余算：{todayPe ? `${num(todayPe, 1)} 倍` : "先填 A 部分"}。</p>
        <div className="mt-3 max-w-[200px]"><NumberField label="分红收益率（%）" value={card.dividendYield} onChange={(v) => set("dividendYield", v)} /></div>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[720px] text-sm">
            <thead className="text-left text-xs text-ink-muted">
              <tr className="border-b border-line">
                <th className="py-2 pr-3 font-normal">情景</th><th className="px-2 py-2 font-normal">发生了什么</th>
                <th className="px-2 py-2 font-normal">盈利年增速 %</th><th className="px-2 py-2 font-normal">十年后市盈率</th>
                <th className="px-2 py-2 text-right font-normal">估值变化/年</th><th className="px-2 py-2 text-right font-normal">年化回报</th><th className="py-2 pl-2 text-right font-normal">十年股价倍数</th>
              </tr>
            </thead>
            <tbody>
              {scenarios.map(({ key, input, result: r }) => (
                <tr key={key} className="border-b border-line align-top last:border-b-0">
                  <td className="whitespace-nowrap py-2 pr-3 font-semibold">{SCENARIO_LABELS[key]}</td>
                  <td className="px-2 py-2"><input aria-label={`${SCENARIO_LABELS[key]} 故事`} value={input.story} onChange={(e) => setScenario(key, { story: e.target.value })} className="w-full min-w-[180px] rounded-lg border border-line px-2 py-1.5 text-sm outline-none focus:border-brand" /></td>
                  <td className="px-2 py-2"><NumberInput label={`${SCENARIO_LABELS[key]} 增速`} value={input.growth} onChange={(v) => setScenario(key, { growth: v })} /></td>
                  <td className="px-2 py-2"><NumberInput label={`${SCENARIO_LABELS[key]} 市盈率`} value={input.exitPe} onChange={(v) => setScenario(key, { exitPe: v })} /></td>
                  <td className="px-2 py-2 text-right tabular-nums">{r ? pct(r.valuationChange, 1, true) : "—"}</td>
                  <td className="px-2 py-2 text-right font-semibold tabular-nums">{r ? pct(r.annualReturn, 1, true) : "—"}</td>
                  <td className="py-2 pl-2 text-right tabular-nums">{r ? `${num(r.priceMultiple, 2)}x` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-3 flex flex-wrap gap-2 text-xs">
          <Verdict ok={bear ? bear.annualReturn >= 0 : null} yes="悲观情景不亏钱：有安全边际" no="悲观情景会亏钱：安全边际不够" />
          <Verdict ok={base ? base.annualReturn > required : null} yes={`中性情景高于要求回报 ${pct(required, 0)}`} no={`中性情景不高于 ${pct(required, 0)}：不如拿指数`} />
        </div>
      </section>

      <section className="rounded-xl border border-line bg-surface p-5" aria-labelledby="questions-title">
        <h2 id="questions-title" className="text-sm font-semibold">B. 十年问题（任何一题答不清，就停在这里）</h2>
        <div className="mt-3 space-y-3">
          {TEN_YEAR_QUESTIONS.map((question, i) => (
            <label key={question} className="block text-xs font-semibold text-ink">
              {i + 1}. {question}
              <textarea value={card.tenYear[i] ?? ""} rows={2}
                onChange={(e) => set("tenYear", TEN_YEAR_QUESTIONS.map((_, j) => (j === i ? e.target.value : card.tenYear[j] ?? "")))}
                className="mt-1 block w-full rounded-lg border border-line px-3 py-2 text-sm font-normal leading-6 outline-none focus:border-brand" />
            </label>
          ))}
        </div>
      </section>

      <section className="rounded-xl border border-line bg-surface p-5" aria-labelledby="metrics-title">
        <h2 id="metrics-title" className="text-sm font-semibold">D. 跟踪指标与预测（写下来，到期回看）</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[600px] text-sm">
            <thead className="text-left text-xs text-ink-muted">
              <tr><th className="py-1 pr-2 font-normal">生意指标</th><th className="px-2 py-1 font-normal">今天</th><th className="px-2 py-1 font-normal">我预计 3 年后</th><th className="py-1 pl-2 font-normal">低于多少说明逻辑有问题</th></tr>
            </thead>
            <tbody>
              {card.metrics.map((metric, i) => (
                <tr key={i}>
                  {(["name", "today", "in3y", "floor"] as const).map((field) => (
                    <td key={field} className="py-1 pr-2">
                      <input aria-label={`指标 ${i + 1} ${field}`} value={metric[field]}
                        onChange={(e) => set("metrics", card.metrics.map((m, j) => (j === i ? { ...m, [field]: e.target.value } : m)))}
                        className="w-full rounded-lg border border-line px-2 py-1.5 text-sm outline-none focus:border-brand" />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-[minmax(0,1fr)_200px]">
          <TextField label="一句话结论" value={card.conclusion ?? ""} onChange={(v) => set("conclusion", v)} placeholder="我每付 100 元，约 X 元买的是今天的盈利，Y 元在赌……" />
          <TextField label="下次复核日期" value={card.reviewOn ?? ""} onChange={(v) => set("reviewOn", v)} type="date" />
        </div>
      </section>

      <div className="sticky bottom-0 flex flex-wrap items-center gap-3 border-t border-line bg-canvas/95 py-3 backdrop-blur">
        <button type="button" disabled={!card.name.trim() || Boolean(idError) || save.isPending} onClick={() => save.mutate()}
          className="inline-flex h-10 items-center gap-2 rounded-lg bg-brand px-4 text-sm font-semibold text-white disabled:opacity-50">
          <Save className="size-4" />{save.isPending ? "保存中…" : isNew ? "保存卡片" : "保存修改"}
        </button>
        {!isNew && (
          <button type="button" disabled={remove.isPending} onClick={() => { if (window.confirm(`删除「${card.name}」这张卡片？`)) remove.mutate(); }}
            className="inline-flex h-10 items-center gap-2 rounded-lg border border-line bg-surface px-4 text-sm font-semibold text-risk disabled:opacity-50">
            <Trash2 className="size-4" />删除
          </button>
        )}
        {(save.error || remove.error) && <span className="text-xs text-risk">{(save.error ?? remove.error)!.message}</span>}
        <span className="text-xs text-ink-muted">保存到 data/value/study.json（会进 git）。这是学习练习，买不买仍走你的投资规则。</span>
      </div>
    </div>
  );
}

function BreakdownResult({ card, unit }: { card: ValuationCard; unit: string }) {
  const r = breakdown(card);
  if (!r) return <div className="rounded-lg bg-surface-muted p-4 text-sm text-ink-muted">填入总市值、扣非净利润和要求回报率后，这里显示拆解结果。</div>;
  const coverage = Math.max(0, Math.min(1, r.coverage));
  const rows = [
    ["所有者盈余", `${num(r.ownerEarnings, 2)} ${unit}`],
    ["不增长价值", `${num(r.noGrowthValue, 1)} ${unit}`],
    ["基本面价值（含净现金）", `${num(r.fundamentalValue, 1)} ${unit}`],
    ["正常化市盈率", r.normalisedPe ? `${num(r.normalisedPe, 1)} 倍` : "—（盈余为负）"],
    ["盈利收益率", pct(r.earningsYield, 1)],
  ];
  return (
    <div className="rounded-lg border border-line p-4" aria-live="polite">
      <p className="text-xs text-ink-muted">基本面覆盖比例</p>
      <p className="mt-1 text-3xl font-semibold tabular-nums">{pct(r.coverage, 0)}</p>
      <div className="mt-3 flex h-3 overflow-hidden rounded-full bg-surface-muted" role="img" aria-label={`基本面 ${pct(r.coverage, 0)}，增长溢价 ${pct(r.growthPremium, 0)}`}>
        <div className="h-full bg-brand" style={{ width: `${coverage * 100}%` }} />
        {coverage < 1 && <div className="h-full bg-warning/50" style={{ width: `${(1 - coverage) * 100}%`, marginLeft: 2 }} />}
      </div>
      <p className="mt-2 flex justify-between text-xs text-ink-muted"><span>今天已经能赚的</span><span>在赌未来增长 {pct(Math.max(0, r.growthPremium), 0)}</span></p>
      <dl className="mt-4 space-y-1.5 text-sm">
        {rows.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-3"><dt className="text-ink-muted">{label}</dt><dd className="font-semibold tabular-nums">{value}</dd></div>
        ))}
      </dl>
      <p className="mt-4 text-sm leading-6">
        我每付 100 元，约 <strong>{Math.round(Math.max(0, r.coverage) * 100)}</strong> 元买的是它今天已经能赚的钱{r.coverage < 1 ? <>，约 <strong>{Math.round(r.growthPremium * 100)}</strong> 元在赌增长</> : "，价格低于不增长价值"}。
      </p>
    </div>
  );
}

function Verdict({ ok, yes, no }: { ok: boolean | null; yes: string; no: string }) {
  if (ok == null) return null;
  return <span className={`rounded-full px-2.5 py-1 font-semibold ${ok ? "bg-brand-soft text-brand" : "bg-risk-soft text-risk"}`}>{ok ? "✓ " : "✗ "}{ok ? yes : no}</span>;
}

function TextField({ label, value, onChange, placeholder, type = "text", disabled }: { label: string; value: string; onChange: (v: string) => void; placeholder?: string; type?: string; disabled?: boolean }) {
  return (
    <label className="text-xs text-ink-muted">
      {label}
      <input type={type} value={value} placeholder={placeholder} disabled={disabled} onChange={(e) => onChange(e.target.value)}
        className="mt-1 block h-9 w-full rounded-lg border border-line bg-surface px-3 text-sm text-ink outline-none focus:border-brand disabled:bg-surface-muted" />
    </label>
  );
}

function NumberField({ label, value, onChange, hint }: { label: string; value: number | null; onChange: (v: number | null) => void; hint?: string }) {
  return (
    <label className="text-xs text-ink-muted">
      {label}
      <NumberInput label={label} value={value} onChange={onChange} />
      {hint && <span className="mt-0.5 block text-[11px]">{hint}</span>}
    </label>
  );
}

function NumberInput({ label, value, onChange }: { label: string; value: number | null; onChange: (v: number | null) => void }) {
  const [text, setText] = useState(value == null ? "" : String(value));
  return (
    <input inputMode="decimal" aria-label={label} value={text}
      onChange={(e) => {
        const raw = e.target.value.replace(/,/g, "");
        setText(e.target.value);
        if (raw.trim() === "") onChange(null);
        else if (!Number.isNaN(Number(raw))) onChange(Number(raw));
      }}
      className="mt-1 block h-9 w-full min-w-[80px] rounded-lg border border-line bg-surface px-3 text-sm tabular-nums text-ink outline-none focus:border-brand" />
  );
}
