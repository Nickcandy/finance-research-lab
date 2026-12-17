export type LetterStatus = "unread" | "reading" | "read" | "carded";
export type LessonStatus = "todo" | "doing" | "done";

export interface LetterEntry {
  status: LetterStatus;
  summary?: string;
  notes?: string;
  finished_on?: string;
  updated_at?: string;
}

export interface LessonEntry {
  status: LessonStatus;
  answers?: string[];
  reflection?: string;
  updated_at?: string;
}

export interface ScenarioCard {
  story: string;
  growth: number | null;
  exitPe: number | null;
}

export interface TrackingMetric {
  name: string;
  today: string;
  in3y: string;
  floor: string;
}

export interface ValuationCard {
  id: string;
  name: string;
  symbol?: string;
  asOf?: string;
  unit?: string;
  price?: number | null;
  marketCap: number | null;
  netProfit: number | null;
  oneOff: number | null;
  depreciation: number | null;
  maintenanceCapex: number | null;
  netCash: number | null;
  requiredReturn: number | null;
  dividendYield: number | null;
  sources?: string;
  scenarios: { bear: ScenarioCard; base: ScenarioCard; bull: ScenarioCard };
  tenYear: string[];
  metrics: TrackingMetric[];
  reviewOn?: string;
  conclusion?: string;
  created_at?: string;
  updated_at?: string;
}

export interface StudyState {
  letter_years: [number, number];
  letters: Record<string, LetterEntry>;
  lessons: Record<string, LessonEntry>;
  cards: ValuationCard[];
}

async function request<T>(url: string, init: RequestInit | undefined, fallback: string): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: { Accept: "application/json", ...(init?.body ? { "Content-Type": "application/json" } : {}) },
    cache: "no-store",
  });
  if (!response.ok) {
    const payload = (await response.json().catch(() => ({}))) as { message?: string };
    throw new Error(payload.message || `${fallback}（HTTP ${response.status}）`);
  }
  return response.json() as Promise<T>;
}

export const loadStudy = () => request<StudyState>("/api/value/state", undefined, "学习记录读取失败");

export const updateLetter = (year: number, patch: Partial<LetterEntry>) =>
  request<LetterEntry>(`/api/value/letters/${year}`, { method: "PUT", body: JSON.stringify(patch) }, "保存失败");

export const updateLesson = (id: string, patch: Partial<LessonEntry>) =>
  request<LessonEntry>(`/api/value/lessons/${id}`, { method: "PUT", body: JSON.stringify(patch) }, "保存失败");

export const saveCard = (card: ValuationCard) =>
  request<ValuationCard>(`/api/value/cards/${card.id}`, { method: "PUT", body: JSON.stringify(card) }, "保存失败");

export const deleteCard = (id: string) =>
  request<ValuationCard>(`/api/value/cards/${id}`, { method: "DELETE" }, "删除失败");

export const LETTER_STATUS_LABELS: Record<LetterStatus, string> = {
  unread: "未读",
  reading: "在读",
  read: "读完",
  carded: "已做主题卡",
};

export const LESSON_STATUS_LABELS: Record<LessonStatus, string> = { todo: "未开始", doing: "进行中", done: "完成" };

export function emptyCard(): ValuationCard {
  return {
    id: "",
    name: "",
    symbol: "",
    asOf: new Date().toISOString().slice(0, 10),
    unit: "亿元",
    price: null,
    marketCap: null,
    netProfit: null,
    oneOff: null,
    depreciation: null,
    maintenanceCapex: null,
    netCash: null,
    requiredReturn: 10,
    dividendYield: null,
    sources: "",
    scenarios: {
      bear: { story: "", growth: null, exitPe: null },
      base: { story: "", growth: null, exitPe: null },
      bull: { story: "", growth: null, exitPe: null },
    },
    tenYear: ["", "", "", "", ""],
    metrics: [
      { name: "", today: "", in3y: "", floor: "" },
      { name: "", today: "", in3y: "", floor: "" },
      { name: "", today: "", in3y: "", floor: "" },
    ],
    reviewOn: "",
    conclusion: "",
  };
}
