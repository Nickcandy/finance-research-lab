"""Archive of every successful DailyRadarSnapshot, so past radars stay browsable.

`reports/daily-radar.json` is atomically replaced on each successful run; before this
module existed the previous radar was simply lost. Each successful snapshot is now also
copied to `reports/history/<run_id>.json` and can be listed or re-read by run ID.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

_RUN_ID_RE = re.compile(r"^\d{8}T\d{6}[+-]\d{4}$")


class HistoryNotFound(LookupError):
    pass


def history_dir(snapshot_path: str | Path) -> Path:
    return Path(snapshot_path).parent / "history"


def is_valid_run_id(run_id: str) -> bool:
    return bool(_RUN_ID_RE.match(run_id))


def history_path(snapshot_path: str | Path, run_id: str) -> Path:
    if not is_valid_run_id(run_id):
        raise HistoryNotFound(f"invalid run id: {run_id!r}")
    return history_dir(snapshot_path) / f"{run_id}.json"


def archive_snapshot(payload: dict[str, Any], snapshot_path: str | Path) -> Path:
    """Write an immutable copy of a validated snapshot into the history folder."""

    run_id = str(payload["run"]["id"])
    target = history_path(snapshot_path, run_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def list_history(snapshot_path: str | Path, *, limit: int = 60) -> list[dict[str, Any]]:
    """Summaries of archived radars, newest first. Unreadable files are skipped."""

    folder = history_dir(snapshot_path)
    if not folder.is_dir():
        return []
    entries: list[dict[str, Any]] = []
    for path in sorted(folder.glob("*.json"), reverse=True):
        if not is_valid_run_id(path.stem):
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            run = payload["run"]
            summary = payload["summary"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        entries.append(
            {
                "run_id": run.get("id", path.stem),
                "generated_at": run.get("generated_at", ""),
                "window_start": run.get("window_start", ""),
                "window_end": run.get("window_end", ""),
                "warning_count": len(run.get("warnings", [])),
                "total_event_count": summary.get("total_event_count", 0),
                "core_event_count": summary.get("core_event_count", 0),
                "critical_event_count": summary.get("critical_event_count", 0),
                "high_event_count": summary.get("high_event_count", 0),
                "alert_count": summary.get("alert_count", 0),
                "research_candidate_count": summary.get("research_candidate_count", 0),
                "top_events": [
                    {"id": event.get("id", ""), "title": event.get("title", "")}
                    for event in payload.get("events", [])[:3]
                ],
            }
        )
        if len(entries) >= limit:
            break
    return entries


def read_history(snapshot_path: str | Path, run_id: str) -> dict[str, Any]:
    from .daily_radar_snapshot import read_daily_radar_snapshot

    path = history_path(snapshot_path, run_id)
    if not path.is_file():
        raise HistoryNotFound(f"radar {run_id} not found in history")
    return read_daily_radar_snapshot(path)
