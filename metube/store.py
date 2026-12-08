"""Persistence of the queue snapshot, download history and the archive."""

from __future__ import annotations

import datetime as _dt
import threading
from typing import Any

from . import config
from .models import QueueItem
from .utils import read_json, write_json

HISTORY_LIMIT = 100

_archive_lock = threading.Lock()


# --------------------------------------------------------------------- queue
def save_queue(items: list[QueueItem]) -> None:
    try:
        write_json(config.queue_path(), [item.to_dict() for item in items])
    except OSError:
        pass


def load_queue() -> list[QueueItem]:
    raw = read_json(config.queue_path(), [])
    if not isinstance(raw, list):
        return []
    items: list[QueueItem] = []
    for entry in raw:
        if isinstance(entry, dict) and entry.get("url"):
            items.append(QueueItem.from_dict(entry))
    return items


def clear_queue() -> None:
    try:
        config.queue_path().unlink(missing_ok=True)
    except OSError:
        pass


# ------------------------------------------------------------------- history
def append_history(
    item: QueueItem,
    *,
    status: str | None = None,
    file_path: str | None = None,
    failure_reason: str | None = None,
) -> None:
    """Append one outcome row (capped at HISTORY_LIMIT rows).

    The outcome fields are passed in explicitly rather than read back off the
    live ``item``: a Retry clicked in the microseconds between setting the
    terminal status and writing the row would otherwise rewrite the outcome.
    """
    rows = load_history()
    rows.append(
        {
            "timestamp": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "title": item.title or item.url,
            "url": item.url,
            "video_id": item.video_id,
            "fmt": item.fmt,
            "quality": item.quality,
            "status": item.status if status is None else status,
            "file_path": item.file_path if file_path is None else file_path,
            "failure_reason": (
                item.failure_reason if failure_reason is None else failure_reason
            ),
            "thumbnail": item.thumbnail,
        }
    )
    if len(rows) > HISTORY_LIMIT:
        rows = rows[-HISTORY_LIMIT:]
    try:
        write_json(config.history_path(), rows)
    except OSError:
        pass


def load_history() -> list[dict[str, Any]]:
    raw = read_json(config.history_path(), [])
    if not isinstance(raw, list):
        return []
    return [row for row in raw if isinstance(row, dict)]


def clear_history() -> None:
    try:
        write_json(config.history_path(), [])
    except OSError:
        pass


# ------------------------------------------------------------------- archive
def load_archive() -> set[str]:
    """Video ids recorded as already downloaded."""
    path = config.archive_path()
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return set()
    ids: set[str] = set()
    for line in text.splitlines():
        value = line.strip()
        # Accept plain ids and full yt-dlp archive lines ("youtube <id>").
        if not value or value.startswith("#"):
            continue
        parts = value.split()
        ids.add(parts[-1])
    return ids


def archive_has(video_id: str | None) -> bool:
    if not video_id:
        return False
    return video_id in load_archive()


def archive_add(video_id: str | None) -> None:
    if not video_id:
        return
    with _archive_lock:
        existing = load_archive()
        if video_id in existing:
            return
        existing.add(video_id)
        try:
            body = "\n".join(sorted(existing)) + "\n"
            path = config.archive_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        except OSError:
            pass


def clear_archive() -> None:
    try:
        config.archive_path().unlink(missing_ok=True)
    except OSError:
        pass
