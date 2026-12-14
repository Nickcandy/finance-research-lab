"""Shared helpers: A-share dates are always Asia/Shanghai, whatever the server's timezone."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

SHANGHAI = ZoneInfo("Asia/Shanghai")


def shanghai_now() -> datetime:
    return datetime.now(SHANGHAI)


def shanghai_today() -> date:
    """Today's trading-calendar date. `date.today()` is wrong on a UTC server before 08:00."""

    return shanghai_now().date()


def atomic_write_json(path: str | Path, data: Any) -> None:
    """Write JSON so readers never see a half-written file."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    temp = Path(temp_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)


def read_json_or_none(path: str | Path) -> Any | None:
    """Read a JSON cache file; a missing or corrupt file counts as a cache miss."""

    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
