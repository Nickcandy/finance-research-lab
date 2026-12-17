from __future__ import annotations

import hashlib
import hmac
import json
import logging
import mimetypes
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Lock, Thread
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlsplit

from .daily_radar_snapshot import InvalidRadarSnapshot, read_daily_radar_snapshot
from .event_analysis import (
    InvalidEventAnalysis,
    event_analysis_path,
    generate_event_analysis,
    read_event_analysis,
    write_failed_event_analysis,
)
from .event_catalog import InvalidEventCatalog, event_catalog_path, read_event_catalog
from .event_sources import SHANGHAI, ThsNewsSource
from .llm.chat_completions_client import ChatCompletionsClient
from .llm.usage import LLMUsageSession
from .llm.usage import daily_usage_report, usage_store_path
from .radar_history import (
    HistoryNotFound,
    archive_snapshot,
    history_path,
    list_history,
    read_history,
)
from .radar_runs import ACTIVE_STATUSES, RESUMABLE_STATUSES, RadarRunStore
from .value_store import DEFAULT_STUDY_PATH, StudyNotFound, StudyStore, StudyValidationError
from .stock_agent import AgentDataConfig, AgentRunStore, build_stock_tools, run_stock_agent
from .workflow import run_daily_radar_workflow
from .watchlist_store import (
    DEFAULT_WATCHLIST_PATH,
    WatchlistConflict,
    WatchlistStore,
    WatchlistSymbolNotFound,
    ensure_watchlist,
)

logger = logging.getLogger(__name__)

_RUN_REF = r"(latest|\d{8}T\d{6}[+-]\d{4})"
_EVENT_ANALYSIS_RE = re.compile(rf"^/api/radars/{_RUN_REF}/events/(evt_[0-9a-f]{{16}})/analysis$")
_EVENT_REPORT_RE = re.compile(rf"^/api/radars/{_RUN_REF}/events/(evt_[0-9a-f]{{16}})/report$")
_HISTORY_ITEM_RE = re.compile(r"^/api/radars/history/(\d{8}T\d{6}[+-]\d{4})$")
_TECHNICAL_RE = re.compile(r"^/api/stocks/([0-9A-Za-z.]{6,9})/technical$")
_AGENT_RUN_RE = re.compile(r"^/api/agent/runs/([0-9T]{15}-[0-9a-f]{6})$")
_VALUE_LETTER_RE = re.compile(r"^/api/value/letters/(\d{4})$")
_VALUE_LESSON_RE = re.compile(r"^/api/value/lessons/([a-z0-9-]{2,40})$")
_VALUE_CARD_RE = re.compile(r"^/api/value/cards/([a-z0-9][a-z0-9-]{0,47})$")
_QUANT_PATHS = {"/api/quant/overview", "/api/quant/backtest", "/api/quant/sweep", "/api/quant/paper"}
SESSION_COOKIE = "frl_session"
ACCESS_PASSWORD_ENV = "FRL_ACCESS_PASSWORD"


class EventNotFound(LookupError):
    pass


class CatalogUnavailable(RuntimeError):
    pass


class AnalysisInProgress(RuntimeError):
    pass


class AnalysisNotApplicable(RuntimeError):
    pass


class RadarGenerationInProgress(RuntimeError):
    pass


@dataclass(frozen=True)
class AnalysisConfig:
    watchlist_path: str | Path = DEFAULT_WATCHLIST_PATH
    a_share_universe_path: str | Path = "data/a_share_universe.csv"
    evidence_cache_path: str | Path = "data/akshare_cache"
    market_cache_path: str | Path = "data/baostock_cache"


@dataclass(frozen=True)
class GenerationConfig:
    snapshot_path: str | Path
    event_cache_path: str | Path = "data/event_cache/ths"
    watchlist_path: str | Path = DEFAULT_WATCHLIST_PATH
    a_share_universe_path: str | Path = "data/a_share_universe.csv"
    evidence_cache_path: str | Path = "data/akshare_cache"
    market_cache_path: str | Path = "data/baostock_cache"

    @property
    def markdown_path(self) -> Path:
        return Path(self.snapshot_path).with_suffix(".md")


class RadarGenerationService:
    def __init__(
        self,
        config: GenerationConfig,
        generate: Callable[[GenerationConfig], dict[str, Any]] | None = None,
    ) -> None:
        self.config = config
        self._generate = generate or _generate_daily_radar
        self._lock = Lock()
        self._store = RadarRunStore(config.snapshot_path)
        self._store.mark_stale_interrupted()
        self._cancel = Event()
        self._active_run_id: str | None = None
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="radar-generation")

    def start(self) -> dict[str, Any]:
        with self._lock:
            current = self._store.current()
            if self._active_run_id is not None:
                assert current is not None
                return {
                    "run_id": self._active_run_id,
                    "status": current["status"],
                    "resumed": False,
                }
            resumed = bool(current and current.get("status") in RESUMABLE_STATUSES)
            if resumed:
                run_id = str(current["run_id"])
                self._store.update(run_id, status="queued", error="", active_claim_hashes=[])
            else:
                window_end = datetime.now(SHANGHAI)
                current = self._store.create(window_end - timedelta(hours=24), window_end)
                run_id = str(current["run_id"])
            self._cancel.clear()
            self._active_run_id = run_id
            self._executor.submit(self._run, run_id, resumed)
            return {"run_id": run_id, "status": "queued", "resumed": resumed}

    def current(self) -> dict[str, Any]:
        return self._store.public_payload()

    def cancel(self) -> dict[str, Any]:
        with self._lock:
            current = self._store.current()
            if current is None:
                raise FileNotFoundError("radar run not found")
            if current.get("status") not in ACTIVE_STATUSES:
                return self._store.public_payload(current)
            self._cancel.set()
            return self._store.public_payload(current)

    def close(self) -> None:
        self._cancel.set()
        self._executor.shutdown(wait=False, cancel_futures=True)

    def _run(self, run_id: str, resumed: bool) -> None:
        try:
            checkpoint = self._store.update(run_id, status="running", error="")
            if resumed:
                items = self._store.load_input(run_id)
            else:
                items = ThsNewsSource(self.config.event_cache_path).fetch(
                    datetime.fromisoformat(checkpoint["window_start"]),
                    datetime.fromisoformat(checkpoint["window_end"]),
                )
                self._store.save_input(run_id, items)
                checkpoint = self._store.update(
                    run_id,
                    progress={"completed": len(items), "total": len(items), "unit": "news"},
                )
            if self._cancel.is_set():
                raise InterruptedError("radar generation cancelled")
            fallback_hashes = tuple(
                content_hash
                for content_hash, status in checkpoint.get("claim_statuses", {}).items()
                if status == "fallback"
            )
            resume_events = checkpoint.get("event_resume", {})
            self._generate(
                self.config,
                items=items,
                as_of=datetime.fromisoformat(checkpoint["window_end"]),
                fallback_claim_hashes=fallback_hashes,
                resume_events=resume_events,
                progress=lambda *args: self._progress(run_id, *args),
                should_cancel=self._cancel.is_set,
            )
        except InterruptedError as exc:
            self._store.update(
                run_id,
                status="interrupted",
                error=str(exc),
                active_claim_hashes=[],
            )
        except Exception as exc:
            logger.exception("radar generation %s failed", run_id)
            current = self._store.current() or {"stage": "fetch_news"}
            self._store.update(
                run_id,
                status="failed",
                error=f"{current.get('stage', 'unknown')}: {exc}",
                active_claim_hashes=[],
            )
        else:
            self._store.update(
                run_id,
                status="succeeded",
                stage="finalize",
                progress={"completed": 1, "total": 1, "unit": "snapshot"},
                error="",
                active_claim_hashes=[],
            )
        finally:
            with self._lock:
                if self._active_run_id == run_id:
                    self._active_run_id = None

    def _progress(
        self,
        run_id: str,
        stage: str,
        completed: int,
        total: int,
        unit: str,
        extra: dict[str, Any],
    ) -> None:
        current = self._store.current()
        if current is None or current.get("run_id") != run_id:
            return
        changes: dict[str, Any] = {
            "stage": stage,
            "progress": {"completed": completed, "total": total, "unit": unit},
        }
        if stage == "extract_claims":
            statuses = dict(current.get("claim_statuses", {}))
            statuses.update({value: "succeeded" for value in extra.get("success_hashes", ())})
            statuses.update({value: "fallback" for value in extra.get("fallback_hashes", ())})
            changes["claim_statuses"] = statuses
            changes["active_claim_hashes"] = list(extra.get("active_hashes", ()))
        event_id = extra.get("event_id")
        event = extra.get("event")
        if isinstance(event_id, str) and isinstance(event, dict):
            event_ids = list(current.get("completed_event_ids", []))
            partial_events = list(current.get("partial_events", []))
            if event_id not in event_ids:
                event_ids.append(event_id)
                partial_events.append(event)
            changes["completed_event_ids"] = event_ids
            changes["partial_events"] = partial_events
            resume_payload = extra.get("resume")
            if isinstance(resume_payload, dict):
                event_resume = dict(current.get("event_resume", {}))
                event_resume[event_id] = resume_payload
                changes["event_resume"] = event_resume
        self._store.update(run_id, **changes)


def _generate_daily_radar(
    config: GenerationConfig,
    *,
    items: tuple[Any, ...],
    as_of: datetime,
    fallback_claim_hashes: tuple[str, ...],
    resume_events: dict[str, Any],
    progress: Callable[..., None],
    should_cancel: Callable[[], bool],
) -> dict[str, Any]:
    ensure_watchlist(config.watchlist_path)
    client = ChatCompletionsClient(usage_session=LLMUsageSession("daily_radar_web"))
    run = run_daily_radar_workflow(
        output_path=config.markdown_path,
        event_cache_path=config.event_cache_path,
        watchlist_path=config.watchlist_path,
        a_share_universe_path=config.a_share_universe_path,
        evidence_cache_path=config.evidence_cache_path,
        market_cache_path=config.market_cache_path,
        refresh_evidence=False,
        json_output_path=config.snapshot_path,
        llm_client=client,
        news_items=items,
        as_of=as_of,
        fallback_claim_hashes=fallback_claim_hashes,
        resume_events=resume_events,
        progress=progress,
        should_cancel=should_cancel,
    )
    if not run.steps or run.steps[-1].status == "error":
        message = run.steps[-1].summary if run.steps else "daily radar generation failed"
        raise RuntimeError(message)
    snapshot = read_daily_radar_snapshot(config.snapshot_path)
    return {"status": "succeeded", "run_id": snapshot["run"]["id"]}


class EventAnalysisService:
    """Single-event deep analysis, for the latest radar or any archived one."""

    def __init__(self, snapshot_path: str | Path, config: AnalysisConfig) -> None:
        self.snapshot_path = Path(snapshot_path)
        self.config = config
        self._lock = Lock()
        self._active: tuple[str, str, str] | None = None
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="event-analysis")

    def load_snapshot(self, run_ref: str = "latest") -> dict[str, Any]:
        if run_ref == "latest":
            return read_daily_radar_snapshot(self.snapshot_path)
        return read_history(self.snapshot_path, run_ref)

    def enrich_snapshot(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        run_id = snapshot["run"]["id"]
        with self._lock:
            active = self._active
        for event in snapshot["all_events"]:
            if event.get("analysis_status") == "not_applicable":
                continue
            if active and active[:2] == (run_id, event["id"]):
                event["analysis_status"] = active[2]
                continue
            path = event_analysis_path(self.snapshot_path, run_id, event["id"])
            if path.is_file():
                try:
                    analysis = read_event_analysis(path, run_id=run_id, event_id=event["id"])
                except InvalidEventAnalysis:
                    event["analysis_status"] = "failed"
                else:
                    event["analysis_status"] = analysis["status"]
        return snapshot

    def start(self, event_id: str, run_ref: str = "latest") -> tuple[HTTPStatus, dict[str, Any]]:
        snapshot, event, rank = self._load_event(event_id, run_ref)
        run_id = snapshot["run"]["id"]
        output_path = event_analysis_path(self.snapshot_path, run_id, event_id)
        try:
            existing = read_event_analysis(output_path, run_id=run_id, event_id=event_id)
        except FileNotFoundError:
            existing = None
        if existing and existing["status"] == "succeeded":
            return HTTPStatus.OK, existing

        with self._lock:
            if self._active is not None:
                if self._active[:2] == (run_id, event_id):
                    return HTTPStatus.ACCEPTED, self._status_payload(*self._active)
                raise AnalysisInProgress("another event analysis is already running")
            self._active = (run_id, event_id, "queued")
            self._executor.submit(self._run, event, run_id, event_id, rank, output_path)
            return HTTPStatus.ACCEPTED, self._status_payload(run_id, event_id, "queued")

    def get(self, event_id: str, run_ref: str = "latest") -> tuple[HTTPStatus, dict[str, Any]]:
        snapshot, _ = self._load_summary(event_id, run_ref)
        run_id = snapshot["run"]["id"]
        with self._lock:
            active = self._active
        if active and active[:2] == (run_id, event_id):
            return HTTPStatus.ACCEPTED, self._status_payload(*active)
        path = event_analysis_path(self.snapshot_path, run_id, event_id)
        return HTTPStatus.OK, read_event_analysis(path, run_id=run_id, event_id=event_id)

    def _load_event(self, event_id: str, run_ref: str) -> tuple[dict[str, Any], Any, int]:
        snapshot, summary = self._load_summary(event_id, run_ref)
        if summary.get("exclusion_reason") == "pure_stock_price_update":
            raise AnalysisNotApplicable("pure stock price updates are not research events")
        catalog_id = snapshot["run"]["event_catalog_id"]
        path = event_catalog_path(self.snapshot_path, catalog_id)
        try:
            events = read_event_catalog(path, catalog_id)
        except (FileNotFoundError, InvalidEventCatalog) as exc:
            raise CatalogUnavailable(str(exc) or "event catalog unavailable") from exc
        event = events.get(event_id)
        if event is None:
            raise EventNotFound("market event not found in catalog")
        return snapshot, event, summary["rank"]

    def _load_summary(self, event_id: str, run_ref: str) -> tuple[dict[str, Any], dict[str, Any]]:
        snapshot = self.load_snapshot(run_ref)
        summary = next(
            (item for item in snapshot["all_events"] if item["id"] == event_id),
            None,
        )
        if summary is None:
            raise EventNotFound("market event not found in this radar")
        return snapshot, summary

    def _run(self, event: Any, run_id: str, event_id: str, rank: int, path: Path) -> None:
        with self._lock:
            self._active = (run_id, event_id, "running")
        try:
            generate_event_analysis(
                event,
                run_id=run_id,
                event_id=event_id,
                rank=rank,
                output_path=path,
                watchlist_path=self.config.watchlist_path,
                a_share_universe_path=self.config.a_share_universe_path,
                evidence_cache_path=self.config.evidence_cache_path,
                market_cache_path=self.config.market_cache_path,
            )
        except Exception as exc:
            logger.exception("event analysis %s/%s failed", run_id, event_id)
            write_failed_event_analysis(
                run_id=run_id,
                event_id=event_id,
                error=str(exc),
                output_path=path,
            )
        finally:
            with self._lock:
                self._active = None

    def close(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)

    @staticmethod
    def _status_payload(run_id: str, event_id: str, status: str) -> dict[str, Any]:
        return {"run_id": run_id, "event_id": event_id, "status": status}


class StockAgentService:
    """Runs research-agent questions in the background and persists each step."""

    def __init__(
        self,
        snapshot_path: str | Path,
        config: AnalysisConfig,
        *,
        client_factory: Callable[[str], Any] | None = None,
        registry_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.store = AgentRunStore(Path(snapshot_path).parent / "agent-runs")
        data = AgentDataConfig(
            a_share_universe_path=config.a_share_universe_path,
            watchlist_path=config.watchlist_path,
            snapshot_path=snapshot_path,
            evidence_cache_path=config.evidence_cache_path,
        )
        self._registry_factory = registry_factory or (lambda: build_stock_tools(data))
        self._client_factory = client_factory or _default_agent_client
        self._lock = Lock()
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="stock-agent")

    def start(self, question: str, symbol: str | None) -> dict[str, Any]:
        question = question.strip()
        if not question:
            raise ValueError("question is required")
        if len(question) > 500:
            raise ValueError("question is too long (max 500 characters)")
        payload = self.store.create(question, symbol)
        self._executor.submit(self._run, payload["id"])
        return payload

    def get(self, run_id: str) -> dict[str, Any]:
        payload = self.store.get(run_id)
        if payload is None:
            raise FileNotFoundError("agent run not found")
        return payload

    def _run(self, run_id: str) -> None:
        payload = self.store.get(run_id)
        if payload is None:
            return
        payload["status"] = "running"
        self.store.save(payload)
        client = self._client_factory(run_id)

        def on_step(step: dict[str, Any]) -> None:
            with self._lock:
                payload["steps"].append(step)
                self.store.save(payload)

        try:
            result = run_stock_agent(
                payload["question"],
                client=client,
                registry=self._registry_factory(),
                symbol=payload["symbol"] or None,
                on_step=on_step,
                scope_id=run_id,
            )
        except Exception as exc:
            logger.exception("stock agent run %s failed", run_id)
            payload["status"] = "failed"
            payload["error"] = str(exc)
        else:
            payload["status"] = result.status
            payload["answer"] = result.answer
            payload["error"] = result.error
        usage = getattr(client, "usage_session", None)
        if usage is not None:
            summary = usage.summary()
            payload["usage"] = {
                "calls": summary.run_call_count,
                "input_tokens": summary.run_input_tokens,
                "output_tokens": summary.run_output_tokens,
                "cost_cny": float(summary.run_cost_cny),
            }
        with self._lock:
            self.store.save(payload)

    def close(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)


def _default_agent_client(run_id: str) -> ChatCompletionsClient:
    return ChatCompletionsClient(usage_session=LLMUsageSession("stock_agent", run_id=run_id))


class RadarScheduler:
    """Start a radar generation at fixed Asia/Shanghai times (e.g. "08:30,20:00").

    Uses the same RadarGenerationService as the button in the UI, so a scheduled run and a
    manual run never overlap: a second start simply reuses the active run.
    """

    def __init__(
        self,
        service: RadarGenerationService,
        times: list[tuple[int, int]],
        *,
        weekdays_only: bool = False,
    ) -> None:
        self.service = service
        self.times = sorted(times)
        self.weekdays_only = weekdays_only
        self._stop = Event()
        self._thread = Thread(target=self._loop, name="radar-scheduler", daemon=True)

    @staticmethod
    def parse(spec: str) -> list[tuple[int, int]]:
        times: list[tuple[int, int]] = []
        for part in spec.split(","):
            part = part.strip()
            if not part:
                continue
            match = re.fullmatch(r"(\d{1,2}):(\d{2})", part)
            if not match or int(match.group(1)) > 23 or int(match.group(2)) > 59:
                raise ValueError(f"invalid schedule time {part!r}; expected HH:MM")
            times.append((int(match.group(1)), int(match.group(2))))
        if not times:
            raise ValueError("schedule needs at least one HH:MM time")
        return times

    def next_run(self, now: datetime) -> datetime:
        day = now.date()
        for offset in range(0, 8):
            candidate_day = day + timedelta(days=offset)
            if self.weekdays_only and candidate_day.weekday() >= 5:
                continue
            for hour, minute in self.times:
                candidate = datetime(
                    candidate_day.year,
                    candidate_day.month,
                    candidate_day.day,
                    hour,
                    minute,
                    tzinfo=SHANGHAI,
                )
                if candidate > now:
                    return candidate
        raise RuntimeError("no scheduled time found")  # unreachable with >=1 time

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            target = self.next_run(datetime.now(SHANGHAI))
            logger.info("next scheduled radar generation at %s", target.isoformat())
            while not self._stop.is_set():
                remaining = (target - datetime.now(SHANGHAI)).total_seconds()
                if remaining <= 0:
                    break
                self._stop.wait(min(remaining, 60))
            if self._stop.is_set():
                return
            try:
                result = self.service.start()
                logger.info("scheduled radar generation: %s", result)
            except Exception:
                logger.exception("scheduled radar generation failed to start")


class SessionAuth:
    """Optional single-password protection for the API.

    Disabled unless a password is configured. The session cookie is an HMAC of the
    password, so changing the password logs every browser out.
    """

    def __init__(self, password: str | None) -> None:
        self.password = password or ""
        self._token = (
            hmac.new(self.password.encode("utf-8"), b"frl-session-v1", hashlib.sha256).hexdigest()
            if self.password
            else ""
        )

    @property
    def enabled(self) -> bool:
        return bool(self.password)

    def check_password(self, candidate: str) -> bool:
        return self.enabled and hmac.compare_digest(
            candidate.encode("utf-8"), self.password.encode("utf-8")
        )

    def session_token(self) -> str:
        return self._token

    def is_authenticated(self, cookie_header: str | None) -> bool:
        if not self.enabled:
            return True
        for part in (cookie_header or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == SESSION_COOKIE and hmac.compare_digest(value, self._token):
                return True
        return False


class RadarServer(ThreadingHTTPServer):
    daemon_threads = True
    analysis_service: EventAnalysisService
    generation_service: RadarGenerationService
    watchlist_store: WatchlistStore
    scheduler: RadarScheduler | None = None
    agent_service: StockAgentService | None = None

    def server_close(self) -> None:
        if self.scheduler is not None:
            self.scheduler.stop()
        if self.agent_service is not None:
            self.agent_service.close()
        if hasattr(self, "analysis_service"):
            self.analysis_service.close()
        if hasattr(self, "generation_service"):
            self.generation_service.close()
        super().server_close()


_PUBLIC_API_PATHS = {"/api/health", "/api/auth/status", "/api/auth/login", "/api/auth/logout"}


class RadarRequestHandler(BaseHTTPRequestHandler):
    server_version = "FinanceResearchLab"
    sys_version = ""

    def __init__(
        self,
        *args: Any,
        snapshot_path: str | Path,
        analysis_service: EventAnalysisService,
        generation_service: RadarGenerationService,
        watchlist_store: WatchlistStore,
        auth: SessionAuth | None = None,
        static_dir: str | Path | None = None,
        scheduler: RadarScheduler | None = None,
        agent_service: StockAgentService | None = None,
        price_cache_path: str | Path = "data/price_cache",
        quant_service: Any = None,
        study_store: StudyStore | None = None,
        **kwargs: Any,
    ) -> None:
        self.snapshot_path = Path(snapshot_path)
        self.analysis_service = analysis_service
        self.generation_service = generation_service
        self.watchlist_store = watchlist_store
        self.auth = auth or SessionAuth(None)
        self.static_dir = Path(static_dir).resolve() if static_dir else None
        self.scheduler = scheduler
        self.agent_service = agent_service
        self.price_cache_path = price_cache_path
        self.quant_service = quant_service
        self.study_store = study_store or StudyStore(DEFAULT_STUDY_PATH)
        super().__init__(*args, **kwargs)

    # ---- dispatch -------------------------------------------------------

    def _route(self) -> tuple[str, dict[str, list[str]]]:
        parsed = urlsplit(self.path)
        return unquote(parsed.path), parse_qs(parsed.query)

    def _guard(self, path: str) -> bool:
        """Return True if the request may proceed; otherwise a 401 was written."""

        if not path.startswith("/api/") or path in _PUBLIC_API_PATHS:
            return True
        if self.auth.is_authenticated(self.headers.get("Cookie")):
            return True
        self._write_json(
            HTTPStatus.UNAUTHORIZED,
            {"error": "unauthorized", "message": "请先登录"},
        )
        return False

    def do_GET(self) -> None:
        path, query = self._route()
        if not path.startswith("/api/"):
            self._serve_static(path)
            return
        if not self._guard(path):
            return
        if path == "/api/health":
            self._write_json(
                HTTPStatus.OK,
                {"status": "ok", "radar_available": self.snapshot_path.is_file()},
            )
            return
        if path == "/api/auth/status":
            self._write_json(
                HTTPStatus.OK,
                {
                    "auth_required": self.auth.enabled,
                    "authenticated": self.auth.is_authenticated(self.headers.get("Cookie")),
                },
            )
            return
        if path == "/api/watchlist":
            items = [_watchlist_payload(item) for item in self.watchlist_store.list()]
            self._write_json(HTTPStatus.OK, {"items": items})
            return
        if path == "/api/stocks/search":
            term = query.get("q", [""])[0]
            items = [_company_payload(item) for item in self.watchlist_store.search(term)]
            self._write_json(HTTPStatus.OK, {"items": items})
            return
        if path == "/api/radars/latest":
            self._write_radar("latest")
            return
        if path == "/api/radars/current":
            self._write_current_radar()
            return
        if path == "/api/radars/history":
            self._write_json(HTTPStatus.OK, {"items": list_history(self.snapshot_path)})
            return
        history_match = _HISTORY_ITEM_RE.match(path)
        if history_match:
            self._write_radar(history_match.group(1))
            return
        if path == "/api/usage":
            self._write_usage(query)
            return
        if path == "/api/schedule":
            self._write_schedule()
            return
        if path in _QUANT_PATHS:
            self._write_quant(path, query)
            return
        if path == "/api/value/state":
            self._write_json(HTTPStatus.OK, self.study_store.state())
            return
        technical_match = _TECHNICAL_RE.match(path)
        if technical_match:
            self._write_technical(technical_match.group(1))
            return
        if path == "/api/agent/runs" and self.agent_service is not None:
            symbol = query.get("symbol", [""])[0] or None
            self._write_json(HTTPStatus.OK, {"items": self.agent_service.store.list(symbol=symbol)})
            return
        agent_match = _AGENT_RUN_RE.match(path)
        if agent_match and self.agent_service is not None:
            try:
                self._write_json(HTTPStatus.OK, self.agent_service.get(agent_match.group(1)))
            except FileNotFoundError:
                self._write_json(
                    HTTPStatus.NOT_FOUND,
                    {"error": "agent_run_not_found", "message": "Agent run not found"},
                )
            return
        analysis_match = _EVENT_ANALYSIS_RE.match(path)
        if analysis_match:
            self._write_analysis(analysis_match.group(2), analysis_match.group(1))
            return
        report_match = _EVENT_REPORT_RE.match(path)
        if report_match:
            self._write_report(report_match.group(2), report_match.group(1))
            return
        self._write_not_found()

    def do_POST(self) -> None:
        path, _ = self._route()
        if not self._guard(path):
            return
        if path == "/api/auth/login":
            self._login()
            return
        if path == "/api/auth/logout":
            self._logout()
            return
        if path == "/api/watchlist":
            self._add_watchlist_item()
            return
        if path == "/api/radars/generate":
            self._generate_radar()
            return
        if path == "/api/radars/current/cancel":
            self._cancel_radar()
            return
        if path == "/api/agent/runs" and self.agent_service is not None:
            self._start_agent()
            return
        match = _EVENT_ANALYSIS_RE.match(path)
        if not match:
            self._write_not_found()
            return
        try:
            status, payload = self.analysis_service.start(match.group(2), match.group(1))
        except Exception as exc:
            self._write_service_error(exc)
        else:
            self._write_json(status, payload)

    def do_PUT(self) -> None:
        path, _ = self._route()
        if not self._guard(path):
            return
        letter = _VALUE_LETTER_RE.match(path)
        lesson = _VALUE_LESSON_RE.match(path)
        card = _VALUE_CARD_RE.match(path)
        if not (letter or lesson or card):
            self._write_not_found()
            return
        try:
            payload = self._read_json_body(max_bytes=64_000)
            if letter:
                result = self.study_store.update_letter(int(letter.group(1)), payload)
            elif lesson:
                result = self.study_store.update_lesson(lesson.group(1), payload)
            else:
                result = self.study_store.save_card(card.group(1), payload)  # type: ignore[union-attr]
        except StudyValidationError as exc:
            self._write_json(HTTPStatus.BAD_REQUEST, {"error": "bad_request", "message": str(exc)})
        except Exception as exc:
            self._write_service_error(exc)
        else:
            self._write_json(HTTPStatus.OK, result)

    def do_DELETE(self) -> None:
        path, _ = self._route()
        if not self._guard(path):
            return
        card = _VALUE_CARD_RE.match(path)
        if card:
            try:
                self._write_json(HTTPStatus.OK, self.study_store.delete_card(card.group(1)))
            except StudyNotFound:
                self._write_json(HTTPStatus.NOT_FOUND, {"error": "card_not_found", "message": "没有这张卡片"})
            return
        prefix = "/api/watchlist/"
        if not path.startswith(prefix):
            self._write_not_found()
            return
        try:
            item = self.watchlist_store.remove(path[len(prefix):])
        except Exception as exc:
            self._write_service_error(exc)
        else:
            self._write_json(HTTPStatus.OK, _watchlist_payload(item))

    # ---- handlers -------------------------------------------------------

    def _read_json_body(self, *, max_bytes: int = 4096) -> Any:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > max_bytes:
            raise ValueError("invalid request body")
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def _login(self) -> None:
        if not self.auth.enabled:
            self._write_json(HTTPStatus.OK, {"auth_required": False, "authenticated": True})
            return
        try:
            payload = self._read_json_body()
        except Exception as exc:
            self._write_service_error(exc)
            return
        password = payload.get("password") if isinstance(payload, dict) else None
        if not isinstance(password, str) or not self.auth.check_password(password):
            time.sleep(1)  # slow down password guessing
            self._write_json(
                HTTPStatus.UNAUTHORIZED,
                {"error": "invalid_password", "message": "密码不正确"},
            )
            return
        cookie = (
            f"{SESSION_COOKIE}={self.auth.session_token()}; Path=/; HttpOnly; "
            f"SameSite=Strict; Max-Age={60 * 60 * 24 * 30}"
        )
        if self.headers.get("X-Forwarded-Proto") == "https":
            cookie += "; Secure"
        self._write_json(
            HTTPStatus.OK,
            {"auth_required": True, "authenticated": True},
            extra_headers={"Set-Cookie": cookie},
        )

    def _logout(self) -> None:
        self._write_json(
            HTTPStatus.OK,
            {"auth_required": self.auth.enabled, "authenticated": not self.auth.enabled},
            extra_headers={
                "Set-Cookie": f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"
            },
        )

    def _add_watchlist_item(self) -> None:
        try:
            payload = self._read_json_body()
            symbol = payload.get("symbol") if isinstance(payload, dict) else None
            if not isinstance(symbol, str) or not symbol.strip():
                raise ValueError("symbol is required")
            item = self.watchlist_store.add(symbol)
        except Exception as exc:
            self._write_service_error(exc)
        else:
            self._write_json(HTTPStatus.CREATED, _watchlist_payload(item))

    def _generate_radar(self) -> None:
        try:
            payload = self.generation_service.start()
        except Exception as exc:
            self._write_service_error(exc)
        else:
            self._write_json(HTTPStatus.ACCEPTED, payload)

    def _write_current_radar(self) -> None:
        try:
            payload = self.generation_service.current()
        except FileNotFoundError:
            self._write_json(
                HTTPStatus.NOT_FOUND,
                {"error": "radar_run_not_found", "message": "Radar run not found"},
            )
        except Exception as exc:
            self._write_service_error(exc)
        else:
            self._write_json(HTTPStatus.OK, payload)

    def _cancel_radar(self) -> None:
        try:
            payload = self.generation_service.cancel()
        except Exception as exc:
            self._write_service_error(exc)
        else:
            self._write_json(HTTPStatus.ACCEPTED, payload)

    def _write_radar(self, run_ref: str) -> None:
        try:
            snapshot = self.analysis_service.load_snapshot(run_ref)
        except (FileNotFoundError, HistoryNotFound):
            self._write_json(
                HTTPStatus.NOT_FOUND,
                {"error": "radar_not_found", "message": "Daily radar snapshot not found"},
            )
        except InvalidRadarSnapshot as exc:
            self._write_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "invalid_radar_snapshot", "message": str(exc)},
            )
        else:
            self._write_json(HTTPStatus.OK, self.analysis_service.enrich_snapshot(snapshot))

    def _write_usage(self, query: dict[str, list[str]]) -> None:
        try:
            days = int(query.get("days", ["30"])[0])
        except ValueError:
            days = 30
        days = max(1, min(days, 365))
        rows = daily_usage_report(usage_store_path(), days=days)
        self._write_json(
            HTTPStatus.OK,
            {
                "days": rows,
                "total_cost_cny": round(sum(float(row["cost_cny"]) for row in rows), 6),
                "total_calls": sum(int(row["call_count"]) for row in rows),
            },
        )

    def _start_agent(self) -> None:
        assert self.agent_service is not None
        try:
            payload = self._read_json_body()
            question = payload.get("question") if isinstance(payload, dict) else None
            symbol = payload.get("symbol") if isinstance(payload, dict) else None
            if not isinstance(question, str):
                raise ValueError("question is required")
            if symbol is not None and (
                not isinstance(symbol, str) or not re.fullmatch(r"[0-9A-Za-z.]{6,9}", symbol)
            ):
                raise ValueError("invalid symbol")
            run = self.agent_service.start(question, symbol.upper() if symbol else None)
        except Exception as exc:
            self._write_service_error(exc)
        else:
            self._write_json(HTTPStatus.ACCEPTED, run)

    def _write_technical(self, symbol: str) -> None:
        from .price_history import load_daily_bars, normalize_symbol
        from .technical_analysis import analyze

        code = normalize_symbol(symbol)
        try:
            bars = load_daily_bars(code, 1000, cache_dir=self.price_cache_path)
            result = analyze(code, bars)
        except ValueError as exc:
            self._write_json(
                HTTPStatus.UNPROCESSABLE_ENTITY,
                {"error": "insufficient_history", "message": str(exc)},
            )
        except Exception as exc:
            logger.exception("technical analysis failed for %s", code)
            self._write_json(
                HTTPStatus.BAD_GATEWAY,
                {"error": "market_data_unavailable", "message": f"行情数据获取失败：{exc}"},
            )
        else:
            company = next(
                (c for c in self.watchlist_store._universe() if c.symbol == code), None
            )
            result["name"] = company.name if company else ""
            result["industry"] = company.industry if company else ""
            self._write_json(HTTPStatus.OK, result)

    def _write_quant(self, path: str, query: dict[str, list[str]]) -> None:
        """Read-only quant pages: local bars, backtests and the paper ledger."""

        try:
            from .quant.web import QuantDataMissing, QuantRequestError
        except ImportError as exc:
            self._write_json(
                HTTPStatus.SERVICE_UNAVAILABLE,
                {
                    "error": "quant_unavailable",
                    "message": f"量化模块未安装（pip install -e '.[quant]'）：{exc.name}",
                },
            )
            return
        service = self.quant_service
        if service is None:
            self._write_json(
                HTTPStatus.SERVICE_UNAVAILABLE,
                {"error": "quant_unavailable", "message": "量化模块未启用"},
            )
            return
        first = {key: values[0] for key, values in query.items() if values}
        symbol = first.pop("symbol", "")
        strategy = first.pop("strategy", "ma")
        try:
            if path == "/api/quant/overview":
                payload = service.overview()
            elif path == "/api/quant/paper":
                payload = service.paper()
            elif path == "/api/quant/sweep":
                payload = service.sweep(symbol, strategy)
            else:
                payload = service.backtest(symbol, strategy, first)
        except QuantRequestError as exc:
            self._write_json(HTTPStatus.BAD_REQUEST, {"error": "bad_request", "message": str(exc)})
        except QuantDataMissing as exc:
            self._write_json(HTTPStatus.NOT_FOUND, {"error": "quant_data_missing", "message": str(exc)})
        except FileNotFoundError as exc:
            self._write_json(
                HTTPStatus.NOT_FOUND,
                {"error": "quant_data_missing", "message": f"找不到量化配置或数据：{exc.filename}"},
            )
        except Exception as exc:
            logger.exception("quant request failed: %s", path)
            self._write_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "quant_failed", "message": f"量化计算失败：{exc}"},
            )
        else:
            self._write_json(HTTPStatus.OK, payload)

    def _write_schedule(self) -> None:
        scheduler = self.scheduler
        if scheduler is None:
            self._write_json(HTTPStatus.OK, {"enabled": False, "times": [], "next_run": None})
            return
        self._write_json(
            HTTPStatus.OK,
            {
                "enabled": True,
                "times": [f"{h:02d}:{m:02d}" for h, m in scheduler.times],
                "weekdays_only": scheduler.weekdays_only,
                "next_run": scheduler.next_run(datetime.now(SHANGHAI)).isoformat(),
            },
        )

    def _write_analysis(self, event_id: str, run_ref: str) -> None:
        try:
            status, payload = self.analysis_service.get(event_id, run_ref)
        except FileNotFoundError:
            self._write_json(
                HTTPStatus.NOT_FOUND,
                {"error": "analysis_not_found", "message": "Event analysis not found"},
            )
        except Exception as exc:
            self._write_service_error(exc)
        else:
            self._write_json(status, payload)

    def _write_report(self, event_id: str, run_ref: str) -> None:
        try:
            _, payload = self.analysis_service.get(event_id, run_ref)
        except Exception as exc:
            self._write_service_error(exc)
            return
        if payload.get("status") != "succeeded":
            self._write_json(
                HTTPStatus.CONFLICT,
                {"error": "analysis_not_succeeded", "message": "Event analysis is not ready"},
            )
            return
        self._write_body(
            HTTPStatus.OK, payload["markdown"].encode("utf-8"), "text/markdown; charset=utf-8"
        )

    # ---- static frontend --------------------------------------------------

    def _serve_static(self, path: str) -> None:
        if self.static_dir is None or not self.static_dir.is_dir():
            self._write_not_found()
            return
        candidate = (self.static_dir / path.lstrip("/")).resolve()
        inside = candidate == self.static_dir or self.static_dir in candidate.parents
        if not inside:
            self._write_not_found()
            return
        if not candidate.is_file():
            # Single-page app: unknown paths (e.g. /events/evt_x, /stocks/688365.SH) render
            # index.html. Only missing build assets are real 404s.
            if path.startswith("/assets/") or path == "/favicon.ico":
                self._write_not_found()
                return
            candidate = self.static_dir / "index.html"
            if not candidate.is_file():
                self._write_not_found()
                return
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in {
            "application/javascript",
            "application/json",
            "image/svg+xml",
        }:
            content_type += "; charset=utf-8"
        cache = (
            "public, max-age=31536000, immutable"
            if "/assets/" in candidate.as_posix()
            else "no-cache"
        )
        self._write_body(HTTPStatus.OK, candidate.read_bytes(), content_type, cache_control=cache)

    # ---- responses --------------------------------------------------------

    def _write_service_error(self, exc: Exception) -> None:
        if isinstance(exc, EventNotFound):
            status, code = HTTPStatus.NOT_FOUND, "event_not_found"
        elif isinstance(exc, HistoryNotFound):
            status, code = HTTPStatus.NOT_FOUND, "radar_not_found"
        elif isinstance(exc, CatalogUnavailable):
            status, code = HTTPStatus.UNPROCESSABLE_ENTITY, "event_catalog_unavailable"
        elif isinstance(exc, AnalysisInProgress):
            status, code = HTTPStatus.CONFLICT, "analysis_in_progress"
        elif isinstance(exc, AnalysisNotApplicable):
            status, code = HTTPStatus.UNPROCESSABLE_ENTITY, "analysis_not_applicable"
        elif isinstance(exc, RadarGenerationInProgress):
            status, code = HTTPStatus.CONFLICT, "radar_generation_in_progress"
        elif isinstance(exc, WatchlistConflict):
            status, code = HTTPStatus.CONFLICT, "watchlist_conflict"
        elif isinstance(exc, WatchlistSymbolNotFound):
            status, code = HTTPStatus.NOT_FOUND, "watchlist_symbol_not_found"
        elif isinstance(exc, (ValueError, json.JSONDecodeError, UnicodeDecodeError)):
            status, code = HTTPStatus.UNPROCESSABLE_ENTITY, "invalid_request"
        elif isinstance(exc, InvalidRadarSnapshot):
            status, code = HTTPStatus.INTERNAL_SERVER_ERROR, "invalid_radar_snapshot"
        elif isinstance(exc, InvalidEventAnalysis):
            status, code = HTTPStatus.INTERNAL_SERVER_ERROR, "invalid_event_analysis"
        elif isinstance(exc, FileNotFoundError):
            status, code = HTTPStatus.NOT_FOUND, "analysis_not_found"
        else:
            logger.exception("unhandled API error on %s %s", self.command, self.path)
            status, code = HTTPStatus.INTERNAL_SERVER_ERROR, "analysis_failed"
        self._write_json(status, {"error": code, "message": str(exc)})

    def _write_not_found(self) -> None:
        self._write_json(
            HTTPStatus.NOT_FOUND,
            {"error": "endpoint_not_found", "message": "API endpoint not found"},
        )

    def _write_json(
        self,
        status: HTTPStatus,
        payload: dict[str, Any],
        *,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self._write_body(
            status,
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            "application/json; charset=utf-8",
            extra_headers=extra_headers,
        )

    def _write_body(
        self,
        status: HTTPStatus,
        encoded: bytes,
        content_type: str,
        *,
        cache_control: str = "no-store",
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", cache_control)
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(encoded)

    def log_message(self, format: str, *args: Any) -> None:
        logger.info("%s %s", self.address_string(), format % args)


def create_server(
    host: str,
    port: int,
    snapshot_path: str | Path,
    *,
    analysis_config: AnalysisConfig | None = None,
    static_dir: str | Path | None = None,
    access_password: str | None = None,
    schedule: str | None = None,
    schedule_weekdays_only: bool = False,
    agent_service: StockAgentService | None = None,
    price_cache_path: str | Path = "data/price_cache",
    quant_service: Any = None,
    study_store: StudyStore | None = None,
) -> RadarServer:
    config = analysis_config or AnalysisConfig()
    agent_service = agent_service or StockAgentService(snapshot_path, config)
    _backfill_history(snapshot_path)
    service = EventAnalysisService(snapshot_path, config)
    generation_service = RadarGenerationService(
        GenerationConfig(
            snapshot_path=snapshot_path,
            watchlist_path=config.watchlist_path,
            a_share_universe_path=config.a_share_universe_path,
            evidence_cache_path=config.evidence_cache_path,
            market_cache_path=config.market_cache_path,
        )
    )
    watchlist_store = WatchlistStore(config.watchlist_path, config.a_share_universe_path)
    if quant_service is None:
        quant_service = _default_quant_service()
    scheduler = (
        RadarScheduler(
            generation_service,
            RadarScheduler.parse(schedule),
            weekdays_only=schedule_weekdays_only,
        )
        if schedule
        else None
    )
    handler = partial(
        RadarRequestHandler,
        snapshot_path=snapshot_path,
        analysis_service=service,
        generation_service=generation_service,
        watchlist_store=watchlist_store,
        auth=SessionAuth(access_password),
        static_dir=static_dir,
        scheduler=scheduler,
        agent_service=agent_service,
        price_cache_path=price_cache_path,
        quant_service=quant_service,
        study_store=study_store or StudyStore(DEFAULT_STUDY_PATH),
    )
    server = RadarServer((host, port), handler)
    server.agent_service = agent_service
    server.analysis_service = service
    server.generation_service = generation_service
    server.watchlist_store = watchlist_store
    server.scheduler = scheduler
    if scheduler is not None:
        scheduler.start()
    return server


def _default_quant_service() -> Any:
    """The quant pages need the optional `quant` extra; without it they answer 503."""

    try:
        from .quant.web import QuantService
    except ImportError:
        logger.info("quant extra not installed; /api/quant/* will answer 503")
        return None
    return QuantService()


def _backfill_history(snapshot_path: str | Path) -> None:
    """Archive a snapshot produced before history existed, so it shows up in the list."""

    try:
        snapshot = read_daily_radar_snapshot(snapshot_path)
    except (FileNotFoundError, InvalidRadarSnapshot):
        return
    try:
        if not history_path(snapshot_path, snapshot["run"]["id"]).is_file():
            archive_snapshot(snapshot, snapshot_path)
    except Exception:
        logger.exception("could not archive existing snapshot")


def _watchlist_payload(item: Any) -> dict[str, Any]:
    return {
        "symbol": item.symbol,
        "name": item.name,
        "market": item.market,
        "themes": list(item.themes),
        "thesis": item.thesis,
        "risks": item.risks,
        "industry": item.industry,
    }


def _company_payload(item: Any) -> dict[str, Any]:
    return {
        "symbol": item.symbol,
        "name": item.name,
        "market": item.market,
        "industry": item.industry,
        "themes": list(item.themes),
    }


def serve(
    host: str,
    port: int,
    snapshot_path: str | Path,
    *,
    analysis_config: AnalysisConfig | None = None,
    static_dir: str | Path | None = None,
    access_password: str | None = None,
    schedule: str | None = None,
    schedule_weekdays_only: bool = False,
) -> None:
    password = access_password if access_password is not None else os.environ.get(
        ACCESS_PASSWORD_ENV
    )
    if host not in {"127.0.0.1", "localhost", "::1"} and not password:
        logger.warning(
            "listening on %s without %s: anyone who can reach this port can trigger "
            "paid LLM runs and edit the watchlist",
            host,
            ACCESS_PASSWORD_ENV,
        )
    server = create_server(
        host,
        port,
        snapshot_path,
        analysis_config=analysis_config,
        static_dir=static_dir,
        access_password=password,
        schedule=schedule,
        schedule_weekdays_only=schedule_weekdays_only,
    )
    frontend = f", frontend from {static_dir}" if static_dir else ""
    auth = "password login on" if password else "no login"
    print(f"serving on http://{host}:{server.server_port} ({auth}{frontend})", flush=True)
    if server.scheduler is not None:
        print(
            "scheduled generation at "
            + ", ".join(f"{h:02d}:{m:02d}" for h, m in server.scheduler.times)
            + " Asia/Shanghai",
            flush=True,
        )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
