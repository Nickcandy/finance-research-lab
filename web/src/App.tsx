import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AppShell } from "./components/AppShell";
import { loadAuthStatus } from "./data/auth";
import { AllEventsPage } from "./pages/AllEventsPage";
import { EventDetailPage } from "./pages/EventDetailPage";
import { HistoryPage } from "./pages/HistoryPage";
import { LoginPage } from "./pages/LoginPage";
import { QuantPage } from "./pages/QuantPage";
import { ValuationPage } from "./pages/ValuationPage";
import { GlossaryPage, LessonPage, LettersPage, ValueHomePage } from "./pages/ValuePages";
import { ResearchPage } from "./pages/ResearchPage";
import { StockPage } from "./pages/StockPage";
import { TodayPage } from "./pages/TodayPage";
import { WatchlistPage } from "./pages/WatchlistPage";

const RUN_ID = /^\d{8}T\d{6}[+-]\d{4}$/;

function currentPage() {
  const path = window.location.pathname;
  const params = new URLSearchParams(window.location.search);
  const requestedRun = params.get("run") ?? "latest";
  const runRef = RUN_ID.test(requestedRun) ? requestedRun : "latest";

  const eventMatch = path.match(/^\/events\/(evt_[a-zA-Z0-9_-]+)$/);
  if (eventMatch) return <EventDetailPage eventId={eventMatch[1]!} runRef={runRef} />;
  const historyMatch = path.match(/^\/history\/([^/]+)$/);
  if (historyMatch) {
    const runId = decodeURIComponent(historyMatch[1]!);
    if (RUN_ID.test(runId)) return <TodayPage key={runId} runRef={runId} />;
  }
  const stockMatch = path.match(/^\/stocks\/([^/]+)$/);
  if (stockMatch) return <StockPage symbol={decodeURIComponent(stockMatch[1]!).toUpperCase()} />;
  if (path === "/history") return <HistoryPage />;
  if (path === "/research") return <ResearchPage />;
  if (path === "/quant") return <QuantPage />;
  const lessonMatch = path.match(/^\/value\/lessons\/([a-z0-9-]+)$/);
  if (lessonMatch) return <LessonPage key={lessonMatch[1]} id={lessonMatch[1]!} />;
  if (path === "/value") return <ValueHomePage />;
  if (path === "/value/letters") return <LettersPage />;
  if (path === "/value/calculator") return <ValuationPage />;
  if (path === "/value/glossary") return <GlossaryPage />;
  if (path === "/watchlist") return <WatchlistPage />;
  if (path === "/events") return <AllEventsPage runRef={runRef} />;
  return <TodayPage />;
}

export default function App() {
  const client = useQueryClient();
  const auth = useQuery({ queryKey: ["auth-status"], queryFn: loadAuthStatus, staleTime: Number.POSITIVE_INFINITY });
  if (auth.isPending) return null;
  if (auth.data?.auth_required && !auth.data.authenticated) {
    return <LoginPage onSuccess={() => void client.invalidateQueries()} />;
  }
  return <AppShell>{currentPage()}</AppShell>;
}
