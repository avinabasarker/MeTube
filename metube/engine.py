"""Download queue engine - parallel-capable, manual-start aware.

Threading contract: this module owns the worker threads plus the yt-dlp
reader threads.  No widget is ever touched from a worker; every UI-facing
change is pushed onto the shared ``queue.Queue`` of events that the Tk main
loop drains.

2.0 changes vs 1.0:
  * Up to 4 concurrent workers (settings.parallel_downloads, default 1).
  * Manual start mode: items stay Queued until start_queue() is called;
    the engine returns to "needs Start" after the queue drains (auto mode
    keeps the old behaviour).
  * Queue reorder support (reorder_queue) for queued items.
  * Aggregate speed tracking for the header stats bar.
  * Archive recording + per-format subfolders + cookies/subtitles plumbing.
"""

from __future__ import annotations

import logging
import queue
import random
import threading
import time
from pathlib import Path
from typing import Any, Callable

import psutil

from . import config, downloader, keepawake, store
from .utils import free_space_bytes, human_mb, speed_to_bytes_per_second
from .downloader import BOT, PERMANENT, TRANSIENT
from .models import (
    FORMAT_FOLDER,
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    STATUS_PAUSED,
    STATUS_QUEUED,
    STATUS_STARTING,
    QueueItem,
    is_terminal,
    status_cooldown,
    status_downloading,
    status_failed,
    status_retrying,
    status_starting_in,
)

log = logging.getLogger("metube.engine")

TRANSIENT_WAITS = (15, 30)
# A bot check is normally about *which* YouTube client asked, not about rate
# limits, so the first answer is to ask with a different client almost at once.
# Only once every client has been tried does the cooldown ladder apply.
BOT_SWITCH_WAITS = 5
# Bounded grace period before the first download of an item, so the metadata
# fetcher can name the file properly instead of falling back to the video id.
TITLE_GRACE_SECONDS = 12.0
COOLDOWN_WAITS = (60, 120, 240)
# Below this, nothing sensible fits anyway and the raw OS error is the least
# useful thing to show - fail with a sentence the user can act on instead.
MIN_FREE_SPACE_BYTES = 100 * 1024 * 1024

MAX_WORKERS = 4


def no_space_reason(free: int, folder: Path) -> str:
    return (
        f"not enough free disk space ({human_mb(free)} left at {folder}) "
        "— free some space, then press Retry"
    )


class QueueManager:
    """Owns the queue, the worker pool and all queue persistence."""

    def __init__(
        self,
        events: "queue.Queue[dict[str, Any]]",
        settings_provider: Callable[[], Any],
        items: list[QueueItem] | None = None,
    ) -> None:
        self.events = events
        self.settings_provider = settings_provider
        self._items: list[QueueItem] = list(items or [])
        self._lock = threading.RLock()
        self._cv = threading.Condition(self._lock)
        self._stop = threading.Event()
        self._started = threading.Event()
        self._paused = False
        self._cancelled_ids: set[str] = set()
        self._workers: list[threading.Thread] = []
        self._active: dict[str, Any] = {}          # item_id -> (item, proc)
        self._claimed: set[str] = set()            # claimed, not yet finished
        self._suspended: list[Any] = []
        self._suspend_lock = threading.Lock()
        self._parallel_limit = 1
        self._processed_since_idle = 0
        self._completed_since_idle = 0
        self._failed_since_idle = 0
        self._has_run_something = False
        self._last_progress_push = 0.0
        self._last_persist = 0.0
        self._persist_lock = threading.Lock()
        self._active_speeds: dict[str, float] = {}
        self.items_added_since_start = 0

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    def start(self) -> None:
        if self._workers:
            return
        self._stop.clear()
        self._refresh_parallel_limit()
        for index in range(MAX_WORKERS):
            thread = threading.Thread(
                target=self._loop, args=(index,), name=f"QueueWorker-{index}", daemon=True
            )
            thread.start()
            self._workers.append(thread)
        log.info(
            "queue engine started (parallel=%s, mode=%s)",
            self._parallel_limit,
            self.settings_provider().queue_mode,
        )

    def _refresh_parallel_limit(self) -> None:
        try:
            limit = int(self.settings_provider().parallel_downloads)
        except Exception:  # noqa: BLE001
            limit = 1
        with self._lock:
            self._parallel_limit = max(1, min(MAX_WORKERS, limit))

    def refresh_settings(self) -> None:
        """Re-read dynamic settings (parallel count) - called after Save."""
        self._refresh_parallel_limit()

    def start_queue(self) -> None:
        """Manual start: begin processing queued items."""
        self._started.set()
        with self._cv:
            self._cv.notify_all()
        log.info("queue started by user")

    def is_running(self) -> bool:
        return self._started.is_set()

    def shutdown(self) -> None:
        self._stop.set()
        self._started.set()
        with self._cv:
            self._cv.notify_all()
        self._terminate_all_active()
        for worker in self._workers:
            if worker.is_alive():
                worker.join(timeout=5)
        keepawake.release()
        log.info("queue engine stopped")

    # ------------------------------------------------------------------
    # state queries (Tk main thread)
    # ------------------------------------------------------------------
    def snapshot(self) -> list[QueueItem]:
        with self._lock:
            return list(self._items)

    def counts(self) -> dict[str, int]:
        with self._lock:
            total = len(self._items)
            completed = sum(1 for i in self._items if i.status == STATUS_COMPLETED)
            failed = sum(1 for i in self._items if i.status.startswith("Failed"))
            active = sum(
                1
                for i in self._items
                if not is_terminal(i.status) and i.status != STATUS_QUEUED
            )
            pending = sum(1 for i in self._items if i.status == STATUS_QUEUED)
            running = self._started.is_set()
        return {
            "total": total,
            "completed": completed,
            "failed": failed,
            "active": active,
            "pending": pending,
            "finished": completed + failed,
            "running": 1 if running else 0,
        }

    def aggregate_speed(self) -> float:
        """Sum of the current speeds of every active download (bytes/s)."""
        with self._lock:
            return float(sum(self._active_speeds.values()))

    def find(self, item_id: str) -> QueueItem | None:
        with self._lock:
            for item in self._items:
                if item.id == item_id:
                    return item
        return None

    def is_paused(self) -> bool:
        with self._lock:
            return self._paused

    # ------------------------------------------------------------------
    # queue mutations
    # ------------------------------------------------------------------
    def add_item(self, item: QueueItem, announce: bool = True) -> None:
        with self._lock:
            self._items.append(item)
        if announce:
            self._push({"type": "item_added", "item": item.to_dict()})
        self.items_added_since_start += 1
        self._persist(force=True)
        self._push_counts()
        with self._cv:
            self._cv.notify_all()

    def remove_item(self, item_id: str) -> None:
        with self._lock:
            self._items = [i for i in self._items if i.id != item_id]
        self._push({"type": "item_removed", "id": item_id})
        self._persist(force=True)
        self._push_counts()

    def retry_item(self, item_id: str) -> None:
        with self._lock:
            item = next((i for i in self._items if i.id == item_id), None)
            if item is None:
                return
            self._cancelled_ids.discard(item_id)
            item.status = STATUS_QUEUED
            item.failure_reason = ""
            item.progress = 0.0
            item.speed = ""
            item.eta = ""
        self._set_fields(
            item_id, status=STATUS_QUEUED, failure_reason="", progress=0.0, speed="", eta=""
        )
        with self._cv:
            self._cv.notify_all()

    def cancel_item(self, item_id: str) -> None:
        self._cancelled_ids.add(item_id)
        with self._lock:
            proc = self._active.get(item_id, (None, None))[1]
        if proc is not None:
            self._terminate_proc(proc)
        else:
            with self._lock:
                item = next((i for i in self._items if i.id == item_id), None)
            if item is not None and not is_terminal(item.status):
                self._set_fields(item_id, status=STATUS_CANCELLED)
        with self._cv:
            self._cv.notify_all()

    def cancel_all(self) -> None:
        with self._lock:
            ids = [i.id for i in self._items if not is_terminal(i.status)]
        for item_id in ids:
            self._cancelled_ids.add(item_id)
        self._terminate_all_active()
        for item_id in ids:
            self._set_fields(item_id, status=STATUS_CANCELLED)
        with self._cv:
            self._cv.notify_all()

    def clear_completed(self) -> None:
        with self._lock:
            finished = [i.id for i in self._items if i.status == STATUS_COMPLETED]
        for item_id in finished:
            self.remove_item(item_id)

    def pause_all(self) -> None:
        with self._lock:
            if self._paused:
                return
            self._paused = True
            active_items = list(self._active.keys())
            procs = [entry[1] for entry in self._active.values() if entry[1] is not None]
        for item_id in active_items:
            self._set_fields(item_id, status=STATUS_PAUSED)
        if procs:
            self._suspend_procs(procs)
            log.info("paused %s active process trees", len(procs))
        with self._cv:
            self._cv.notify_all()

    def resume_all(self) -> None:
        with self._lock:
            if not self._paused:
                return
            self._paused = False
            active_ids = list(self._active.keys())
        self._resume_procs()
        for item_id in active_ids:
            item = self.find(item_id)
            if item is not None:
                self._set_fields(
                    item_id,
                    status=status_downloading(
                        f"{item.progress:.1f}", item.speed, item.eta
                    ),
                )
        with self._cv:
            self._cv.notify_all()

    def reorder_queue(self, order_ids: list[str]) -> None:
        """Reorder items to match ``order_ids`` (drag & drop from the UI).

        Items not mentioned keep their relative order at the end.  Persisted
        and announced so every card re-grids.
        """
        with self._lock:
            by_id = {item.id: item for item in self._items}
            ordered: list[QueueItem] = []
            for item_id in order_ids:
                item = by_id.pop(item_id, None)
                if item is not None:
                    ordered.append(item)
            ordered.extend(by_id.values())
            self._items = ordered
        self._persist(force=True)
        self._push({"type": "queue_reordered", "order": [i.id for i in self._items]})

    # ------------------------------------------------------------------
    # event / persistence helpers
    # ------------------------------------------------------------------
    def _push(self, event: dict[str, Any]) -> None:
        try:
            self.events.put_nowait(event)
        except queue.Full:  # pragma: no cover - unbounded queue
            pass

    def _push_counts(self) -> None:
        self._push({"type": "queue_changed", "counts": self.counts()})

    def _set_fields(self, item_id: str, **fields: Any) -> None:
        with self._lock:
            item = next((i for i in self._items if i.id == item_id), None)
            if item is None:
                return
            for key, value in fields.items():
                setattr(item, key, value)
        payload = dict(fields)
        payload["id"] = item_id
        self._push({"type": "item_updated", "fields": payload})
        self._persist()

    def _persist(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and (now - self._last_persist) < 0.5:
            return
        if not self._persist_lock.acquire(blocking=False):
            return
        try:
            self._last_persist = now
            store.save_queue(self.snapshot())
        finally:
            self._persist_lock.release()

    # ------------------------------------------------------------------
    # worker pool
    # ------------------------------------------------------------------
    def _loop(self, worker_id: int) -> None:
        while not self._stop.is_set():
            try:
                if self._paused:
                    self._wait_for_resume()
                    continue
                if not self._started.is_set():
                    with self._cv:
                        self._cv.wait(timeout=0.3)
                    continue
                item = self._claim_next()
                if item is None:
                    self._maybe_go_idle()
                    with self._cv:
                        self._cv.wait(timeout=0.3)
                    continue
                self._run_item(item)
            except Exception:  # noqa: BLE001 - worker must survive
                log.exception("queue worker iteration failed")
                time.sleep(0.5)

    def _claim_next(self) -> QueueItem | None:
        """Atomically claim the first queued item when a slot is free."""
        with self._lock:
            if len(self._claimed) >= self._parallel_limit:
                return None
            for item in self._items:
                if item.status == STATUS_QUEUED:
                    item.status = STATUS_STARTING
                    item.failure_reason = ""
                    self._claimed.add(item.id)
                    return item
        return None

    def _maybe_go_idle(self) -> None:
        """When nothing is queued or active, end the run (manual mode)."""
        with self._lock:
            any_pending = any(
                i.status in (STATUS_QUEUED, STATUS_STARTING) for i in self._items
            )
            any_active = bool(self._active)
            was_running = self._started.is_set()
            if any_pending or any_active or not was_running:
                return
            if self.settings_provider().queue_mode == "auto":
                # Keep the engine armed: new items start by themselves (v1 behaviour).
                if self._has_run_something:
                    self._has_run_something = False
                    completed, failed = self._completed_since_idle, self._failed_since_idle
                    self._completed_since_idle = 0
                    self._failed_since_idle = 0
                else:
                    completed, failed = 0, 0
            else:
                self._started.clear()
                if self._has_run_something:
                    self._has_run_something = False
                    completed, failed = self._completed_since_idle, self._failed_since_idle
                    self._completed_since_idle = 0
                    self._failed_since_idle = 0
                else:
                    completed, failed = 0, 0
        keepawake.release()
        if completed or failed:
            self._push({"type": "queue_finished", "completed": completed, "failed": failed})
            log.info("queue idle: %s completed, %s failed", completed, failed)
        self._push({"type": "engine_state", "running": self.is_running()})
        self._push_counts()

    def _await_title(self, item: QueueItem, timeout: float = TITLE_GRACE_SECONDS) -> None:
        """Give the metadata fetcher a bounded moment to resolve the title."""
        if item.title:
            return
        deadline = time.monotonic() + max(0.0, timeout)
        while time.monotonic() < deadline:
            if item.title or self._stop.is_set() or self._is_cancelled(item) or self._paused:
                return
            with self._cv:
                self._cv.wait(timeout=0.1)

    def _run_item(self, item: QueueItem) -> None:
        try:
            self._run_item_inner(item)
        finally:
            # Every exit path (folder errors, cancellations, failures) must
            # release the claim so the parallel cap stays correct.
            self._unregister_proc(item)

    def _run_item_inner(self, item: QueueItem) -> None:
        settings = self.settings_provider()
        low, high = settings.validated_delays()

        self._await_title(item)

        # Anti-bot delay before every start except the very first of a run
        # (kept on in parallel mode; each worker staggers independently).
        with self._lock:
            first_of_run = not self._has_run_something
        if not first_of_run:
            delay = random.uniform(float(low), float(high))
            if not self._countdown(item, delay):
                return

        attempt = 0
        cooldown = 0
        client_index = 0
        player_client = ""
        while not self._stop.is_set():
            if self._is_cancelled(item):
                self._finish_cancelled(item)
                return

            # Honour a pause taken while we were between attempts.
            if self._paused:
                self._set_fields(item.id, status=STATUS_PAUSED)
                self._wait_for_resume()
                if self._stop.is_set():
                    return
                if self._is_cancelled(item):
                    self._finish_cancelled(item)
                    return

            settings = self.settings_provider()
            base_folder = config.resolve_download_folder(settings.download_folder)
            if bool(settings.get("download_subfolders", True)):
                folder = base_folder / FORMAT_FOLDER.get(item.fmt, item.fmt)
            else:
                folder = base_folder
            try:
                folder.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                self._fail(item, f"cannot create download folder: {exc}")
                return

            free = free_space_bytes(folder)
            if free is not None and free < MIN_FREE_SPACE_BYTES:
                self._fail(item, no_space_reason(free, folder))
                return

            self._set_fields(
                item.id,
                status=status_downloading("0", "", ""),
                progress=0.0,
                speed="",
                eta="",
                failure_reason="",
            )
            keepawake.set_enabled(bool(settings.get("keep_awake", True)))

            item.title = item.title or item.video_id or "video"
            try:
                result = downloader.run_download(
                    item,
                    folder,
                    player_client=player_client,
                    settings=settings.as_dict(),
                    on_progress=self._make_progress(item),
                    register_proc=lambda proc: self._register_proc(item, proc, settings),
                    should_cancel=lambda: self._is_cancelled(item) or self._stop.is_set(),
                )
            except Exception as exc:  # noqa: BLE001 - one bad item must not kill a worker
                log.exception("run_download crashed")
                result = downloader.DownloadResult(ok=False, stderr=f"ERROR: {exc}")
            finally:
                self._unregister_proc(item)

            if self._stop.is_set() and not result.file_path:
                self._finish_cancelled(item)
                return
            if result.cancelled or self._is_cancelled(item):
                self._cleanup_partials(folder, result.base_title)
                self._finish_cancelled(item)
                return
            if result.ok:
                self._complete(item, result.file_path, settings)
                return

            kind, reason = downloader.classify_failure(
                result.stderr, browser=downloader.cookies_browser(settings)
            )

            if kind == BOT and client_index < len(downloader.BOT_CLIENT_FALLBACKS):
                player_client = downloader.BOT_CLIENT_FALLBACKS[client_index]
                client_index += 1
                log.info(
                    "bot check on %s - retrying with player_client=%s",
                    item.url,
                    player_client,
                )
                self._set_fields(item.id, failure_reason=reason)
                if not self._wait(item, BOT_SWITCH_WAITS, status_cooldown):
                    return
                continue

            if kind == BOT and cooldown < len(COOLDOWN_WAITS):
                wait = COOLDOWN_WAITS[cooldown]
                cooldown += 1
                self._set_fields(item.id, failure_reason=reason)
                if not self._wait(item, wait, status_cooldown):
                    return
                continue
            if kind == TRANSIENT and attempt < len(TRANSIENT_WAITS):
                wait = TRANSIENT_WAITS[attempt]
                attempt += 1
                self._set_fields(item.id, failure_reason=reason)
                if not self._wait(
                    item, wait, lambda r: status_retrying(attempt, len(TRANSIENT_WAITS))
                ):
                    return
                continue

            self._fail(item, reason)
            return

    # ------------------------------------------------------------------
    # per-download plumbing
    # ------------------------------------------------------------------
    def _register_proc(self, item: QueueItem, proc, settings) -> None:
        with self._lock:
            self._active[item.id] = (item, proc)
            became_active = len(self._active) == 1
            self._has_run_something = True
            self._processed_since_idle += 1
        if became_active:
            keepawake.acquire()
        # Pause can land between the status change and the subprocess actually
        # existing; suspend the fresh tree immediately if that happened.
        if self._paused:
            self._suspend_procs([proc])
            self._set_fields(item.id, status=STATUS_PAUSED)
            log.info("paused immediately after spawn")

    def _unregister_proc(self, item: QueueItem) -> None:
        with self._lock:
            entry = self._active.pop(item.id, None)
            self._active_speeds.pop(item.id, None)
            self._claimed.discard(item.id)
            became_idle = not self._active
        if entry is not None and became_idle:
            keepawake.release()

    def _clear_active_all(self) -> None:
        with self._lock:
            self._active.clear()
            self._active_speeds.clear()
            self._claimed.clear()
            self._suspended = []

    def _make_progress(self, item: QueueItem) -> Callable[[str, str, str], None]:
        def _on_progress(percent: str, speed: str, eta: str) -> None:
            try:
                value = float((percent or "0").replace("%", "").strip())
            except ValueError:
                value = 0.0
            now = time.monotonic()
            if item.status == STATUS_PAUSED:
                return
            if value >= 100.0 and item.fmt in ("MP3", "M4A"):
                status = "Converting audio…"
            else:
                status = status_downloading(percent.strip() or "0", speed, eta)
            item.progress = value
            item.speed = speed
            item.eta = eta
            with self._lock:
                self._active_speeds[item.id] = speed_to_bytes_per_second(speed)
            if now - self._last_progress_push < 0.25:
                self._persist()
                return
            self._last_progress_push = now
            self._push(
                {
                    "type": "item_updated",
                    "fields": {
                        "id": item.id,
                        "status": status,
                        "progress": value,
                        "speed": speed,
                        "eta": eta,
                    },
                }
            )
            self._persist()

        return _on_progress

    def _complete(self, item: QueueItem, file_path: str, settings) -> None:
        self._set_fields(
            item.id,
            status=STATUS_COMPLETED,
            file_path=file_path,
            progress=100.0,
            failure_reason="",
            speed="",
            eta="",
        )
        self._completed_since_idle += 1
        try:
            store.append_history(
                item,
                status=STATUS_COMPLETED,
                file_path=file_path,
                failure_reason="",
            )
            if bool(settings.get("archive_enabled", False)):
                store.archive_add(item.video_id)
        except Exception:  # noqa: BLE001
            log.exception("history/archive append failed")
        log.info("completed: %s -> %s", item.title, file_path)

    def _fail(self, item: QueueItem, reason: str) -> None:
        self._set_fields(
            item.id,
            status=status_failed(reason),
            failure_reason=reason,
            speed="",
            eta="",
        )
        self._failed_since_idle += 1
        try:
            store.append_history(
                item,
                status=status_failed(reason),
                failure_reason=reason,
            )
        except Exception:  # noqa: BLE001
            log.exception("history append failed")
        log.warning("failed: %s :: %s", item.title, reason)

    def _finish_cancelled(self, item: QueueItem) -> None:
        self._set_fields(item.id, status=STATUS_CANCELLED, speed="", eta="")
        log.info("cancelled: %s", item.title)

    def _cleanup_partials(self, folder: Path, base_title: str) -> None:
        try:
            for entry in Path(folder).iterdir():
                if entry.is_file() and entry.name.endswith((".part", ".ytdl", ".tmp")):
                    if not base_title or entry.stem.startswith(base_title):
                        try:
                            entry.unlink()
                        except OSError:
                            pass
        except OSError:
            pass

    # ------------------------------------------------------------------
    # wait plumbing
    # ------------------------------------------------------------------
    def _is_cancelled(self, item: QueueItem) -> bool:
        return item.id in self._cancelled_ids

    def _countdown(self, item: QueueItem, seconds: float) -> bool:
        total = max(1, int(round(seconds)))
        for remaining in range(total, 0, -1):
            if self._stop.is_set() or self._is_cancelled(item):
                if self._is_cancelled(item):
                    self._finish_cancelled(item)
                return False
            self._set_fields(item.id, status=status_starting_in(remaining))
            if not self._sleep(1.0, item):
                if self._is_cancelled(item):
                    self._finish_cancelled(item)
                return False
        return True

    def _wait(self, item: QueueItem, seconds: int, formatter: Callable[[int], str]) -> bool:
        remaining = int(seconds)
        while remaining > 0:
            if self._stop.is_set() or self._is_cancelled(item):
                if self._is_cancelled(item):
                    self._finish_cancelled(item)
                return False
            self._set_fields(item.id, status=formatter(remaining))
            if not self._sleep(1.0, item):
                if self._is_cancelled(item):
                    self._finish_cancelled(item)
                return False
            remaining -= 1
        return True

    def _sleep(self, seconds: float, item: QueueItem | None = None) -> bool:
        end = time.monotonic() + seconds
        while True:
            if self._stop.is_set():
                return False
            if item is not None and self._is_cancelled(item):
                return False
            if self._paused:
                if item is not None:
                    self._set_fields(item.id, status=STATUS_PAUSED)
                self._wait_for_resume()
                if self._stop.is_set():
                    return False
                continue
            remaining = end - time.monotonic()
            if remaining <= 0:
                return True
            with self._cv:
                self._cv.wait(timeout=min(0.2, remaining))

    def _wait_for_resume(self) -> None:
        with self._cv:
            while self._paused and not self._stop.is_set():
                self._cv.wait(timeout=0.2)

    # ------------------------------------------------------------------
    # process tree control
    # ------------------------------------------------------------------
    def _collect_tree(self, proc) -> list[Any]:
        try:
            root = psutil.Process(proc.pid)
            return list(root.children(recursive=True)) + [root]
        except Exception:  # noqa: BLE001
            return []

    def _suspend_procs(self, procs: list[Any]) -> None:
        with self._suspend_lock:
            suspended = []
            for proc in procs:
                for candidate in self._collect_tree(proc):
                    try:
                        candidate.suspend()
                        suspended.append(candidate)
                    except psutil.Error:
                        pass
            self._suspended.extend(suspended)

    def _resume_procs(self) -> None:
        with self._suspend_lock:
            suspended = list(self._suspended)
            self._suspended = []
        for candidate in reversed(suspended):
            try:
                candidate.resume()
            except Exception:  # noqa: BLE001
                pass

    def _terminate_proc(self, proc) -> None:
        victims = self._collect_tree(proc)
        if not victims:
            try:
                proc.terminate()
            except Exception:  # noqa: BLE001
                pass
            return
        for victim in victims:
            try:
                victim.terminate()
            except psutil.Error:
                pass
        _, alive = psutil.wait_procs(victims, timeout=3)
        for victim in alive:
            try:
                victim.kill()
            except psutil.Error:
                pass

    def _terminate_all_active(self) -> None:
        with self._lock:
            procs = [entry[1] for entry in self._active.values() if entry[1] is not None]
        for proc in procs:
            self._terminate_proc(proc)
        self._clear_active_all()
