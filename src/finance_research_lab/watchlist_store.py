from __future__ import annotations

import csv
import os
import shutil
import tempfile
from dataclasses import asdict
from pathlib import Path
from threading import Lock

from .models import AShareCompany, WatchlistItem
from .news_trace import load_a_share_universe, load_watchlist


class WatchlistConflict(ValueError):
    pass


class WatchlistSymbolNotFound(LookupError):
    pass


DEFAULT_WATCHLIST_PATH = "data/watchlist.csv"
EXAMPLE_WATCHLIST_PATH = "data/watchlist.example.csv"


def ensure_watchlist(path: str | Path, example: str | Path = EXAMPLE_WATCHLIST_PATH) -> Path:
    """Create the personal watchlist from the tracked example on first use.

    The web UI edits the watchlist; editing the git-tracked example file directly
    made every UI change show up as a repository diff.
    """

    target = Path(path)
    source = Path(example)
    if not target.exists() and source.is_file() and target.resolve() != source.resolve():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    return target


class WatchlistStore:
    def __init__(self, watchlist_path: str | Path, universe_path: str | Path) -> None:
        self.watchlist_path = Path(watchlist_path)
        self.universe_path = Path(universe_path)
        self._lock = Lock()
        self._universe_cache: tuple[float, list[AShareCompany]] | None = None

    def list(self) -> list[WatchlistItem]:
        with self._lock:
            return self._load()

    def symbols(self) -> set[str]:
        return {item.symbol for item in self.list()}

    def search(self, query: str, *, limit: int = 20) -> list[AShareCompany]:
        term = query.strip().casefold()
        if not term:
            return []
        companies = self._universe()
        exact = [c for c in companies if c.symbol.casefold() == term or c.name.casefold() == term]
        prefix = [
            c
            for c in companies
            if c not in exact
            and (c.symbol.casefold().startswith(term) or c.name.casefold().startswith(term))
        ]
        rest = [
            c
            for c in companies
            if c not in exact
            and c not in prefix
            and (term in c.symbol.casefold() or term in c.name.casefold())
        ]
        return [*exact, *prefix, *rest][:limit]

    def _load(self) -> list[WatchlistItem]:
        if not self.watchlist_path.exists():
            return []
        return load_watchlist(self.watchlist_path)

    def _universe(self) -> list[AShareCompany]:
        """The universe CSV has thousands of rows; re-read it only when it changes."""

        mtime = self.universe_path.stat().st_mtime
        cached = self._universe_cache
        if cached is None or cached[0] != mtime:
            cached = (mtime, load_a_share_universe(self.universe_path))
            self._universe_cache = cached
        return cached[1]

    def add(self, symbol: str) -> WatchlistItem:
        normalized = symbol.strip().upper()
        with self._lock:
            items = self._load()
            if any(item.symbol == normalized for item in items):
                raise WatchlistConflict(f"{normalized} is already in watchlist")
            company = next(
                (value for value in self._universe() if value.symbol == normalized),
                None,
            )
            if company is None:
                raise WatchlistSymbolNotFound(f"A-share symbol not found: {normalized}")
            item = WatchlistItem(
                symbol=company.symbol,
                name=company.name,
                market=company.market,
                themes=company.themes,
                industry=company.industry,
            )
            self._write((*items, item))
            return item

    def remove(self, symbol: str) -> WatchlistItem:
        normalized = symbol.strip().upper()
        with self._lock:
            items = self._load()
            existing = next((item for item in items if item.symbol == normalized), None)
            if existing is None:
                raise WatchlistSymbolNotFound(f"watchlist symbol not found: {normalized}")
            self._write(tuple(item for item in items if item.symbol != normalized))
            return existing

    def _write(self, items: tuple[WatchlistItem, ...]) -> None:
        self.watchlist_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{self.watchlist_path.name}.",
            suffix=".tmp",
            dir=self.watchlist_path.parent,
        )
        temporary = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=("symbol", "name", "market", "themes", "thesis", "risks", "industry"),
                    lineterminator="\n",
                )
                writer.writeheader()
                for item in items:
                    row = asdict(item)
                    row["themes"] = ";".join(item.themes)
                    writer.writerow(row)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.watchlist_path)
        finally:
            temporary.unlink(missing_ok=True)
