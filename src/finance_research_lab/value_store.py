"""Value-investing study state: shareholder-letter progress, lesson notes and valuation cards.

One JSON file (``data/value/study.json``), committed to git on purpose: it is the study log.
Course text lives in the frontend; this store only keeps what the reader writes.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Any

from .event_sources import SHANGHAI

DEFAULT_STUDY_PATH = Path("data/value/study.json")
FIRST_LETTER_YEAR = 1977
LETTER_STATUSES = {"unread", "reading", "read", "carded"}
LESSON_STATUSES = {"todo", "doing", "done"}
LESSON_ID = re.compile(r"^[a-z0-9-]{2,40}$")
CARD_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")
MAX_TEXT = 4000
MAX_CARD_BYTES = 32_000
MAX_CARDS = 200


class StudyValidationError(ValueError):
    """Rejected input (HTTP 400)."""


class StudyNotFound(LookupError):
    """Unknown card (HTTP 404)."""


def _now() -> str:
    return datetime.now(SHANGHAI).isoformat(timespec="seconds")


def _text(payload: dict, key: str) -> str | None:
    value = payload.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise StudyValidationError(f"{key} 必须是文本")
    if len(value) > MAX_TEXT:
        raise StudyValidationError(f"{key} 太长（最多 {MAX_TEXT} 字）")
    return value.strip()


class StudyStore:
    def __init__(self, path: str | Path = DEFAULT_STUDY_PATH, *, latest_letter_year: int | None = None) -> None:
        self.path = Path(path)
        if latest_letter_year is None:
            today = datetime.now(SHANGHAI)
            # each year's letter comes out at the end of February of the following year
            latest_letter_year = today.year - (1 if today.month >= 3 else 2)
        self.latest_letter_year = latest_letter_year
        self._lock = Lock()

    # ---- io ---------------------------------------------------------------

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"letters": {}, "lessons": {}, "cards": {}}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        for key in ("letters", "lessons", "cards"):
            data.setdefault(key, {})
        return data

    def _write(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)

    # ---- api --------------------------------------------------------------

    def state(self) -> dict[str, Any]:
        with self._lock:
            data = self._read()
        return {
            "letter_years": [FIRST_LETTER_YEAR, self.latest_letter_year],
            "letters": data["letters"],
            "lessons": data["lessons"],
            "cards": sorted(data["cards"].values(), key=lambda c: c.get("updated_at", ""), reverse=True),
        }

    def update_letter(self, year: int, payload: Any) -> dict[str, Any]:
        if not FIRST_LETTER_YEAR <= year <= self.latest_letter_year:
            raise StudyValidationError(f"没有 {year} 年的股东信")
        if not isinstance(payload, dict):
            raise StudyValidationError("请求格式不对")
        with self._lock:
            data = self._read()
            entry = dict(data["letters"].get(str(year), {"status": "unread"}))
            status = payload.get("status")
            if status is not None:
                if status not in LETTER_STATUSES:
                    raise StudyValidationError(f"未知状态：{status}")
                if status in {"read", "carded"} and entry.get("status") not in {"read", "carded"}:
                    entry["finished_on"] = _now()[:10]
                entry["status"] = status
            for key in ("summary", "notes"):
                value = _text(payload, key)
                if value is not None:
                    entry[key] = value
            entry["updated_at"] = _now()
            data["letters"][str(year)] = entry
            self._write(data)
        return entry

    def update_lesson(self, lesson_id: str, payload: Any) -> dict[str, Any]:
        if not LESSON_ID.match(lesson_id):
            raise StudyValidationError("课程编号不对")
        if not isinstance(payload, dict):
            raise StudyValidationError("请求格式不对")
        with self._lock:
            data = self._read()
            entry = dict(data["lessons"].get(lesson_id, {"status": "todo"}))
            status = payload.get("status")
            if status is not None:
                if status not in LESSON_STATUSES:
                    raise StudyValidationError(f"未知状态：{status}")
                entry["status"] = status
            answers = payload.get("answers")
            if answers is not None:
                if not isinstance(answers, list) or len(answers) > 20:
                    raise StudyValidationError("answers 必须是列表")
                cleaned = []
                for answer in answers:
                    if not isinstance(answer, str) or len(answer) > MAX_TEXT:
                        raise StudyValidationError("回答必须是文本，且不超过 4000 字")
                    cleaned.append(answer.strip())
                entry["answers"] = cleaned
            for key in ("reflection",):
                value = _text(payload, key)
                if value is not None:
                    entry[key] = value
            entry["updated_at"] = _now()
            data["lessons"][lesson_id] = entry
            self._write(data)
        return entry

    def save_card(self, card_id: str, payload: Any) -> dict[str, Any]:
        if not CARD_ID.match(card_id):
            raise StudyValidationError("卡片编号只能用小写字母、数字和连字符")
        if not isinstance(payload, dict):
            raise StudyValidationError("请求格式不对")
        name = payload.get("name")
        if not isinstance(name, str) or not name.strip() or len(name) > 80:
            raise StudyValidationError("卡片要有名称（80 字以内）")
        if len(json.dumps(payload, ensure_ascii=False)) > MAX_CARD_BYTES:
            raise StudyValidationError("卡片内容太长")
        with self._lock:
            data = self._read()
            if card_id not in data["cards"] and len(data["cards"]) >= MAX_CARDS:
                raise StudyValidationError("卡片太多了，先删掉一些")
            card = {**payload, "id": card_id, "name": name.strip(), "updated_at": _now()}
            card.setdefault("created_at", data["cards"].get(card_id, {}).get("created_at", card["updated_at"]))
            data["cards"][card_id] = card
            self._write(data)
        return card

    def delete_card(self, card_id: str) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            card = data["cards"].pop(card_id, None)
            if card is None:
                raise StudyNotFound(card_id)
            self._write(data)
        return card
