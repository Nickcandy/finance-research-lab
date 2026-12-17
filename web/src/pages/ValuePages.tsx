import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, BookOpen, CheckCircle2, Circle, CircleDashed, ExternalLink, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { MiniMarkdown } from "../components/MiniMarkdown";
import { ValueHeader } from "../components/ValueNav";
import { GLOSSARY, GLOSSARY_BY_ID, LESSONS, LETTERS_INDEX_URL, letterUrl, STUDY_PLAN, type Lesson } from "../content/valueCourse";
import {
  LESSON_STATUS_LABELS,
  LETTER_STATUS_LABELS,
  loadStudy,
  updateLesson,
  updateLetter,
  type LessonEntry,
  type LessonStatus,
  type LetterEntry,
  type LetterStatus,
  type StudyState,
} from "../data/value";

const PAGE = "mx-auto max-w-5xl px-4 py-7 sm:px-7 lg:py-10";

function useStudy() {
  return useQuery({ queryKey: ["value-study"], queryFn: loadStudy, retry: false });
}

function letterYears(state: StudyState | undefined) {
  const [first, last] = state?.letter_years ?? [1977, 2025];
  return Array.from({ length: last - first + 1 }, (_, i) => first + i);
}

/** Which lessons point at a given letter year. */
const LESSONS_BY_YEAR = LESSONS.reduce<Record<number, Lesson[]>>((acc, lesson) => {
  for (const reading of lesson.readings) if (reading.year) (acc[reading.year] ??= []).push(lesson);
  return acc;
}, {});

function StudyError({ message }: { message: string }) {
  return <p className="mt-6 rounded-xl border border-risk/20 bg-risk-soft p-4 text-sm text-risk">学习记录读取失败：{message}</p>;
}

// ---- overview -----------------------------------------------------------------------------------

export function ValueHomePage() {
  const study = useStudy();
  const years = letterYears(study.data);
  const letters = study.data?.letters ?? {};
  const lessons = study.data?.lessons ?? {};
  const lettersDone = years.filter((y) => ["read", "carded"].includes(letters[y]?.status ?? "")).length;
  const lessonsDone = LESSONS.filter((l) => lessons[l.id]?.status === "done").length;
  const nextLetter = years.find((y) => !["read", "carded"].includes(letters[y]?.status ?? ""));
  const nextLesson = LESSONS.find((l) => lessons[l.id]?.status !== "done");

  return (
    <div className={PAGE}>
      <ValueHeader title="价值投资" subtitle="以巴菲特、芒格的一手材料为主线，用英文读原文。课程按 8 个主题组织，每课都落到一个练习上；股东信记进度，估值用计算器算出来。这是学习工具，不是买卖建议。" />
      {study.isError && <StudyError message={study.error.message} />}

      <div className="mt-6 grid grid-cols-2 overflow-hidden rounded-xl border border-line bg-surface lg:grid-cols-4">
        {[
          { label: "股东信第一遍", value: `${lettersDone} / ${years.length}`, note: "1977 年起，每封写一句英文摘要" },
          { label: "课程", value: `${lessonsDone} / ${LESSONS.length}`, note: "学习方法 + 8 个主题" },
          { label: "估值卡", value: String(study.data?.cards.length ?? 0), note: "买入拆解 + 十年情景" },
          { label: "术语", value: String(GLOSSARY.length), note: "中英对照" },
        ].map((tile) => (
          <div key={tile.label} className="border-b border-r border-line p-4 last:border-r-0 lg:border-b-0">
            <p className="text-xs text-ink-muted">{tile.label}</p>
            <p className="mt-2 text-2xl font-semibold tabular-nums">{tile.value}</p>
            <p className="mt-1 text-xs text-ink-muted">{tile.note}</p>
          </div>
        ))}
      </div>

      {(nextLetter || nextLesson) && (
        <section className="mt-6 rounded-xl border border-brand/25 bg-brand-soft p-5" aria-label="下一步">
          <h2 className="text-sm font-semibold text-brand">下一步</h2>
          <div className="mt-3 flex flex-wrap gap-3 text-sm">
            {nextLesson && (
              <a href={`/value/lessons/${nextLesson.id}`} className="inline-flex items-center gap-2 rounded-lg bg-surface px-3 py-2 font-semibold hover:text-brand">
                <BookOpen className="size-4" aria-hidden="true" />Lesson {nextLesson.number}: {nextLesson.title}
              </a>
            )}
            {nextLetter && (
              <a href={letterUrl(nextLetter)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 rounded-lg bg-surface px-3 py-2 font-semibold hover:text-brand">
                <ExternalLink className="size-4" aria-hidden="true" />读 {nextLetter} 年股东信
              </a>
            )}
          </div>
        </section>
      )}

      <section className="mt-6" aria-labelledby="lessons-title">
        <h2 id="lessons-title" className="text-sm font-semibold">课程</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {LESSONS.map((lesson) => (
            <LessonTile key={lesson.id} lesson={lesson} entry={lessons[lesson.id]} />
          ))}
        </div>
      </section>

      <section className="mt-8 rounded-xl border border-line bg-surface p-5" aria-labelledby="plan-title">
        <h2 id="plan-title" className="text-sm font-semibold">2027 学习安排（每周约 4 小时）</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="text-left text-xs text-ink-muted">
              <tr className="border-b border-line"><th className="py-2 pr-3 font-normal">阶段</th><th className="px-3 py-2 font-normal">时间</th><th className="px-3 py-2 font-normal">读</th><th className="py-2 pl-3 font-normal">做</th></tr>
            </thead>
            <tbody>
              {STUDY_PLAN.map((row) => (
                <tr key={row.stage} className="border-b border-line last:border-b-0 align-top">
                  <td className="py-2 pr-3 font-semibold">{row.stage}</td>
                  <td className="px-3 py-2 tabular-nums text-ink-muted">{row.period}</td>
                  <td className="px-3 py-2">{row.read}</td>
                  <td className="py-2 pl-3">{row.practice}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-xs leading-5 text-ink-muted">
          和量化部分的关系：核心仓拿宽基指数，本身就是巴菲特给大多数人的建议；量化页研究的是指数怎么拿（趋势规则能否降低回撤）。价值投资的练习场是个股卫星仓：先写逻辑卡、用计算器拆解，买不买仍按你的投资规则。
        </p>
      </section>
    </div>
  );
}

function StatusIcon({ status }: { status?: LessonStatus }) {
  if (status === "done") return <CheckCircle2 className="size-4 text-brand" aria-label="完成" />;
  if (status === "doing") return <CircleDashed className="size-4 text-warning" aria-label="进行中" />;
  return <Circle className="size-4 text-line" aria-label="未开始" />;
}

function LessonTile({ lesson, entry }: { lesson: Lesson; entry?: LessonEntry }) {
  return (
    <a href={`/value/lessons/${lesson.id}`} className="group rounded-xl border border-line bg-surface p-4 hover:border-brand/40">
      <div className="flex items-start justify-between gap-3">
        <p className="text-[11px] font-semibold tracking-[0.12em] text-ink-muted">LESSON {lesson.number}</p>
        <StatusIcon status={entry?.status} />
      </div>
      <h3 className="mt-1 font-semibold group-hover:text-brand">{lesson.title}</h3>
      <p className="text-xs text-ink-muted">{lesson.titleZh}</p>
      <p className="mt-2 text-sm leading-6">{lesson.summary}</p>
    </a>
  );
}

// ---- lesson -------------------------------------------------------------------------------------

export function LessonPage({ id }: { id: string }) {
  const lesson = LESSONS.find((l) => l.id === id);
  const study = useStudy();
  if (!lesson) {
    return (
      <div className={PAGE}>
        <ValueHeader title="找不到这一课" />
        <a href="/value" className="mt-6 inline-block text-sm font-semibold text-brand hover:underline">回到学习总览</a>
      </div>
    );
  }
  const index = LESSONS.indexOf(lesson);
  const prev = LESSONS[index - 1];
  const next = LESSONS[index + 1];
  const entry = study.data?.lessons[lesson.id];

  return (
    <div className={PAGE}>
      <ValueHeader title={`Lesson ${lesson.number} · ${lesson.title}`} subtitle={`${lesson.titleZh}：${lesson.summaryZh}`} />
      {study.isError && <StudyError message={study.error.message} />}

      <article className="mt-6 rounded-xl border border-line bg-surface p-5 sm:p-7">
        <p className="text-base font-semibold leading-7">{lesson.summary}</p>
        {lesson.sections.map((section) => (
          <section key={section.heading} className="mt-6">
            <h2 className="border-b border-line pb-1 text-[15px] font-semibold">{section.heading}</h2>
            <div className="mt-2"><MiniMarkdown text={section.body} /></div>
            <p className="mt-3 rounded-lg bg-surface-muted px-3 py-2 text-xs leading-5 text-ink-muted">中文要点：{section.zh}</p>
          </section>
        ))}
      </article>

      <section className="mt-6 rounded-xl border border-line bg-surface p-5" aria-labelledby="readings-title">
        <h2 id="readings-title" className="text-sm font-semibold">Read the originals</h2>
        <ul className="mt-3 space-y-2 text-sm">
          {lesson.readings.map((reading) => {
            const href = reading.url ?? (reading.year ? letterUrl(reading.year) : undefined);
            const label = reading.label ?? `${reading.year} shareholder letter`;
            const status = reading.year ? study.data?.letters[reading.year]?.status : undefined;
            return (
              <li key={label} className="flex flex-wrap items-baseline gap-x-2">
                {href ? <a href={href} target="_blank" rel="noreferrer" className="font-semibold text-brand hover:underline">{label}</a> : <span className="font-semibold">{label}</span>}
                <span className="text-ink-muted">— {reading.focus}</span>
                {status && status !== "unread" && <span className="rounded-full bg-brand-soft px-2 text-[11px] font-semibold text-brand">{LETTER_STATUS_LABELS[status]}</span>}
              </li>
            );
          })}
        </ul>
      </section>

      <section className="mt-6 rounded-xl border border-line bg-surface p-5" aria-labelledby="words-title">
        <h2 id="words-title" className="text-sm font-semibold">Words to know</h2>
        <dl className="mt-3 grid gap-3 sm:grid-cols-2">
          {lesson.terms.map((termId) => {
            const term = GLOSSARY_BY_ID[termId];
            if (!term) return null;
            return (
              <div key={term.id} className="rounded-lg border border-line p-3">
                <dt className="text-sm font-semibold">{term.en} <span className="font-normal text-ink-muted">· {term.zh}</span></dt>
                <dd className="mt-1 text-xs leading-5 text-ink-muted">{term.definition}</dd>
              </div>
            );
          })}
        </dl>
      </section>

      {study.isPending ? <p className="mt-6 text-sm text-ink-muted">正在读取学习记录…</p> : <LessonWorkbook key={lesson.id} lesson={lesson} entry={entry} />}

      <nav className="mt-8 flex justify-between gap-3 text-sm font-semibold" aria-label="上一课和下一课">
        {prev ? <a href={`/value/lessons/${prev.id}`} className="inline-flex items-center gap-1.5 text-brand hover:underline"><ArrowLeft className="size-4" />Lesson {prev.number}</a> : <span />}
        {next ? <a href={`/value/lessons/${next.id}`} className="inline-flex items-center gap-1.5 text-brand hover:underline">Lesson {next.number}<ArrowRight className="size-4" /></a> : <span />}
      </nav>
    </div>
  );
}

function LessonWorkbook({ lesson, entry }: { lesson: Lesson; entry?: LessonEntry }) {
  const client = useQueryClient();
  const [answers, setAnswers] = useState<string[]>(() => lesson.questions.map((_, i) => entry?.answers?.[i] ?? ""));
  const save = useMutation({
    mutationFn: (patch: Partial<LessonEntry>) => updateLesson(lesson.id, patch),
    onSuccess: () => client.invalidateQueries({ queryKey: ["value-study"] }),
  });
  const status = entry?.status ?? "todo";
  const dirty = answers.some((a, i) => a !== (entry?.answers?.[i] ?? ""));

  return (
    <section className="mt-6 rounded-xl border border-line bg-surface p-5" aria-labelledby="workbook-title">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="workbook-title" className="text-sm font-semibold">Questions · 用英文回答</h2>
        <div className="flex gap-1" role="group" aria-label="课程状态">
          {(["todo", "doing", "done"] as LessonStatus[]).map((s) => (
            <button key={s} type="button" onClick={() => save.mutate({ status: s })} aria-pressed={status === s}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${status === s ? "bg-brand text-white" : "bg-surface-muted text-ink-muted hover:text-ink"}`}>
              {LESSON_STATUS_LABELS[s]}
            </button>
          ))}
        </div>
      </div>
      <ol className="mt-4 space-y-4">
        {lesson.questions.map((question, i) => (
          <li key={question}>
            <label className="block text-sm font-semibold" htmlFor={`${lesson.id}-q${i}`}>{i + 1}. {question}</label>
            <textarea id={`${lesson.id}-q${i}`} value={answers[i]} rows={3} placeholder="Answer in English…"
              onChange={(e) => setAnswers((all) => all.map((a, j) => (j === i ? e.target.value : a)))}
              className="mt-2 w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm leading-6 outline-none focus:border-brand" />
          </li>
        ))}
      </ol>
      <div className="mt-3 flex items-center gap-3">
        <button type="button" disabled={!dirty || save.isPending} onClick={() => save.mutate({ answers })}
          className="h-9 rounded-lg bg-brand px-4 text-sm font-semibold text-white disabled:opacity-50">
          {save.isPending ? "保存中…" : "保存回答"}
        </button>
        {save.isError && <span className="text-xs text-risk">{save.error.message}</span>}
        {!dirty && entry?.updated_at && <span className="text-xs text-ink-muted">已保存 {entry.updated_at.slice(0, 16).replace("T", " ")}</span>}
      </div>

      <div className="mt-6 rounded-lg bg-brand-soft p-4">
        <h3 className="text-sm font-semibold text-brand">Exercise</h3>
        <p className="mt-1 text-sm leading-6">{lesson.exercise.en}</p>
        <p className="mt-1 text-xs text-ink-muted">{lesson.exercise.zh}</p>
        {lesson.exercise.href && (
          <a href={lesson.exercise.href} className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-brand hover:underline">
            {lesson.exercise.cta ?? "Open"}<ArrowRight className="size-4" />
          </a>
        )}
      </div>
    </section>
  );
}

// ---- letters ------------------------------------------------------------------------------------

type LetterFilter = "all" | "todo" | "done";

export function LettersPage() {
  const study = useStudy();
  const [filter, setFilter] = useState<LetterFilter>("all");
  const years = letterYears(study.data);
  const letters = study.data?.letters ?? {};
  const isDone = (y: number) => ["read", "carded"].includes(letters[y]?.status ?? "");
  const shown = years.filter((y) => filter === "all" || (filter === "done" ? isDone(y) : !isDone(y)));
  const done = years.filter(isDone).length;

  return (
    <div className={PAGE}>
      <ValueHeader title="股东信" subtitle="第一遍从 1977 年读起，每周 3–5 封。每封读完用一句英文写下“今年他最想说什么”。原文在伯克希尔官网，链接直接打开。" />
      {study.isError && <StudyError message={study.error.message} />}

      <div className="mt-6 flex flex-wrap items-center gap-3">
        <div className="h-2 min-w-[160px] flex-1 overflow-hidden rounded-full bg-surface-muted" role="progressbar" aria-valuemin={0} aria-valuemax={years.length} aria-valuenow={done} aria-label="第一遍进度">
          <div className="h-full rounded-full bg-brand" style={{ width: `${(done / Math.max(1, years.length)) * 100}%` }} />
        </div>
        <span className="text-sm font-semibold tabular-nums">{done} / {years.length} 封</span>
        <div className="flex gap-1" role="group" aria-label="筛选">
          {([["all", "全部"], ["todo", "未读完"], ["done", "已读完"]] as [LetterFilter, string][]).map(([key, label]) => (
            <button key={key} type="button" onClick={() => setFilter(key)} aria-pressed={filter === key}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${filter === key ? "bg-brand text-white" : "bg-surface-muted text-ink-muted hover:text-ink"}`}>{label}</button>
          ))}
        </div>
        <a href={LETTERS_INDEX_URL} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline">官网目录<ExternalLink className="size-3.5" /></a>
      </div>

      {study.isPending && <p className="mt-4 text-sm text-ink-muted">正在读取学习记录…</p>}
      {study.data && (
        <div className="mt-4 space-y-2">
          {shown.map((year) => <LetterRow key={year} year={year} entry={letters[year]} />)}
        </div>
      )}
      <p className="mt-4 text-xs leading-5 text-ink-muted">另外值得读、官网没有的：合伙人信（1957–1970）、《格雷厄姆-多德村的超级投资者》（1984）、2008 年《纽约时报》文章《Buy American. I Am.》。</p>
    </div>
  );
}

function LetterRow({ year, entry }: { year: number; entry?: LetterEntry }) {
  const client = useQueryClient();
  const [summary, setSummary] = useState(entry?.summary ?? "");
  const [notes, setNotes] = useState(entry?.notes ?? "");
  const [open, setOpen] = useState(false);
  const save = useMutation({
    mutationFn: (patch: Partial<LetterEntry>) => updateLetter(year, patch),
    onSuccess: () => client.invalidateQueries({ queryKey: ["value-study"] }),
  });
  const status = entry?.status ?? "unread";
  const dirty = summary !== (entry?.summary ?? "") || notes !== (entry?.notes ?? "");
  const lessons = LESSONS_BY_YEAR[year] ?? [];

  return (
    <article className="rounded-xl border border-line bg-surface px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <a href={letterUrl(year)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-base font-semibold tabular-nums hover:text-brand">
          {year}<ExternalLink className="size-3.5 text-ink-muted" aria-hidden="true" />
        </a>
        <select value={status} aria-label={`${year} 年阅读状态`} disabled={save.isPending}
          onChange={(e) => save.mutate({ status: e.target.value as LetterStatus })}
          className={`h-8 rounded-lg border border-line px-2 text-xs font-semibold ${status === "unread" ? "bg-surface text-ink-muted" : "bg-brand-soft text-brand"}`}>
          {(Object.keys(LETTER_STATUS_LABELS) as LetterStatus[]).map((s) => <option key={s} value={s}>{LETTER_STATUS_LABELS[s]}</option>)}
        </select>
        {lessons.map((lesson) => (
          <a key={lesson.id} href={`/value/lessons/${lesson.id}`} className="rounded-full bg-surface-muted px-2 py-0.5 text-[11px] text-ink-muted hover:text-brand">L{lesson.number} {lesson.titleZh}</a>
        ))}
        <span className="min-w-0 flex-1 truncate text-sm text-ink-muted">{entry?.summary}</span>
        <button type="button" onClick={() => setOpen((v) => !v)} className="text-xs font-semibold text-brand hover:underline" aria-expanded={open}>
          {open ? "收起" : entry?.summary ? "编辑" : "写摘要"}
        </button>
      </div>
      {open && (
        <div className="mt-3 space-y-2">
          <label className="block text-xs text-ink-muted">
            One sentence: what did he most want to say this year?
            <input value={summary} onChange={(e) => setSummary(e.target.value)} placeholder="In English…"
              className="mt-1 block w-full rounded-lg border border-line px-3 py-2 text-sm text-ink outline-none focus:border-brand" />
          </label>
          <label className="block text-xs text-ink-muted">
            笔记（摘句注明出处、生词、和哪一课/哪只持仓有关）
            <textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={3}
              className="mt-1 block w-full rounded-lg border border-line px-3 py-2 text-sm leading-6 text-ink outline-none focus:border-brand" />
          </label>
          <div className="flex items-center gap-3">
            <button type="button" disabled={!dirty || save.isPending}
              onClick={() => save.mutate({ summary, notes, ...(status === "unread" ? { status: "read" as LetterStatus } : {}) })}
              className="h-8 rounded-lg bg-brand px-3 text-xs font-semibold text-white disabled:opacity-50">
              {save.isPending ? "保存中…" : status === "unread" ? "保存并标为读完" : "保存"}
            </button>
            {save.isError && <span className="text-xs text-risk">{save.error.message}</span>}
            {entry?.finished_on && <span className="text-xs text-ink-muted">读完于 {entry.finished_on}</span>}
          </div>
        </div>
      )}
    </article>
  );
}

// ---- glossary -----------------------------------------------------------------------------------

export function GlossaryPage() {
  const [query, setQuery] = useState("");
  const terms = useMemo(() => {
    const q = query.trim().toLowerCase();
    const sorted = [...GLOSSARY].sort((a, b) => a.en.localeCompare(b.en));
    return q ? sorted.filter((t) => `${t.en} ${t.zh} ${t.definition}`.toLowerCase().includes(q)) : sorted;
  }, [query]);
  const lessonsFor = (id: string) => LESSONS.filter((l) => l.terms.includes(id));

  return (
    <div className={PAGE}>
      <ValueHeader title="术语表" subtitle="中英对照。英文释义是为了练习用英文理解概念；出处标的是最值得读的那一年或那一章。" />
      <label className="mt-6 flex items-center gap-2 rounded-lg border border-line bg-surface px-3 py-2.5">
        <Search className="size-4 text-ink-muted" aria-hidden="true" />
        <span className="sr-only">搜索术语</span>
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="搜索英文、中文或释义" className="min-w-0 flex-1 bg-transparent text-sm outline-none" />
      </label>
      <div className="mt-4 overflow-hidden rounded-xl border border-line bg-surface">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-ink-muted">
            <tr className="border-b border-line"><th className="px-4 py-2 font-normal">English</th><th className="px-3 py-2 font-normal">中文</th><th className="px-3 py-2 font-normal">Definition</th><th className="px-4 py-2 font-normal">出处 / 课程</th></tr>
          </thead>
          <tbody>
            {terms.map((term) => (
              <tr key={term.id} className="border-b border-line align-top last:border-b-0">
                <td className="px-4 py-2.5 font-semibold">{term.en}</td>
                <td className="whitespace-nowrap px-3 py-2.5">{term.zh}</td>
                <td className="px-3 py-2.5 leading-6 text-ink-muted">{term.definition}</td>
                <td className="px-4 py-2.5 text-xs text-ink-muted">
                  {term.source && <p>{term.source}</p>}
                  {lessonsFor(term.id).map((l) => <a key={l.id} href={`/value/lessons/${l.id}`} className="mr-2 text-brand hover:underline">L{l.number}</a>)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {terms.length === 0 && <p className="p-6 text-center text-sm text-ink-muted">没有找到。</p>}
      </div>
    </div>
  );
}
