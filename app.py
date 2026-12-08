"""MeTube 2.0 entry point and main window (cross-platform).

Threading rules: widgets are created and mutated only on the Tk main thread.
Background workers push plain dicts onto ``self.events`` and the ``after(100)``
poller applies them.
"""

from __future__ import annotations

import datetime as _dt
import logging
import os
import queue
import sys
import threading
import time as _time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk

from metube import (
    binaries,
    config,
    downloader,
    fonts,
    keepawake,
    logger,
    notify,
    settings as settings_module,
    single_instance,
    sound,
    store,
    updater,
    utils,
)
from metube.engine import QueueManager
from metube.metadata import MetadataFetcher
from metube.models import STATUS_COMPLETED, STATUS_QUEUED, QueueItem
from metube.theme import BG, init_fonts, app_icon_photo
from metube.ui.dialogs import FirstRunDialog, RestoreSessionDialog
from metube.ui.history_view import HistoryView
from metube.ui.main_view import MainView
from metube.ui.settings_view import SettingsView
from metube.ui.sidebar import Sidebar
from metube.ui.widgets import Toast

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

log = logging.getLogger("metube.app")

EVENTS_PER_TICK = 40

DEFAULT_GEOMETRY = "1120x720"


class App(ctk.CTk):
    def __init__(self, skip_modals: bool = False, autostart: bool = True) -> None:
        # Make the bundled Inter family visible to fontconfig/GDI *before*
        # the Tk root exists (idempotent; main() calls this too).
        fonts.ensure_fonts()
        super().__init__()
        self.skip_modals = skip_modals
        self.autostart = autostart
        self.withdraw()

        self.title("MeTube")
        self._set_window_icon()
        self.minsize(920, 600)
        self.configure(fg_color=BG)

        init_fonts(self)
        self._apply_geometry()

        self.settings = settings_module.load_settings()
        self._folder_notice = ""
        if settings_module.settings_exist() and not self.settings.get("first_run", False):
            self._folder_notice = self._ensure_download_folder()

        self.events: "queue.Queue[dict]" = queue.Queue()
        self.queue_manager = QueueManager(self.events, self.get_settings)
        self.metadata = MetadataFetcher(self.events, self.get_settings)
        self.thumb_loader = None  # created with the UI (needs icon size)
        self.cards: dict[str, object] = {}
        self._thumb_images: dict[str, object] = {}
        self._views: dict[str, ctk.CTkFrame] = {}
        self._current_view = "queue"
        self.engine_ready = False
        self._closing = False
        self._poll_job: str | None = None
        self._topmost_job: str | None = None
        self._anim_job: str | None = None
        self._updater_running = False
        self._dnd_ok = False
        self._tray = None

        self._build_ui()
        self._sync_main_dropdowns()
        self._setup_drag_and_drop()
        self._setup_tray()
        # The main window must be visible BEFORE any modal dialog: a
        # transient window whose master is withdrawn is refused or left
        # unfocused by some window managers (GNOME/Mutter via XWayland),
        # which made the first-run dialog never appear on real desktops.
        self._show_main_window()
        if not skip_modals:
            self._maybe_first_run()
        if not skip_modals:
            self._maybe_restore()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(150, self._ensure_window_shown)
        self.after(900, self._ensure_window_shown)
        self.after(120, self._startup_tasks)
        self._poll_job = self.after(100, self._poll_events)

    # ==================================================================
    # construction helpers
    # ==================================================================
    def _set_window_icon(self) -> None:
        try:
            if os.name == "nt":
                icon = config.resource_path("assets/icons/icon.ico")
                if icon.exists():
                    self.iconbitmap(str(icon))
            else:
                png = config.resource_path("assets/icons/app_256.png")
                if not png.exists():
                    png = config.resource_path("assets/icons/app.png")
                if png.exists():
                    self.iconphoto(True, tk.PhotoImage(file=str(png)))
        except Exception:  # noqa: BLE001 - icon is cosmetic
            log.debug("could not set the window icon", exc_info=True)

    def _apply_geometry(self) -> None:
        try:
            self.geometry(DEFAULT_GEOMETRY)
        except Exception:  # noqa: BLE001
            pass

    def _restore_geometry(self) -> None:
        """Apply the remembered window geometry (clamped to the screen)."""
        if not bool(self.settings.get("remember_window", True)):
            return
        geometry = str(self.settings.get("window_geometry", "") or "")
        if not geometry:
            return
        try:
            size, _, offset = geometry.partition("+")
            width, _, height = size.partition("x")
            width = max(920, min(int(width), self.winfo_screenwidth() - 40))
            height = max(600, min(int(height), self.winfo_screenheight() - 60))
            x, _, y = offset.partition("+")
            x = max(0, min(int(x), self.winfo_screenwidth() - width))
            y = max(0, min(int(y), self.winfo_screenheight() - height))
            self.geometry(f"{width}x{height}+{x}+{y}")
        except (ValueError, TypeError):
            log.debug("stored geometry %r unusable", geometry)

    def _show_main_window(self) -> None:
        """Map the (fully built) main window and wait (bounded) until the
        window manager has really shown it, so modal dialogs never attach
        to an unmapped master."""
        try:
            self.deiconify()
            self.lift()
            self.update_idletasks()
            deadline = _time.monotonic() + 1.0
            while not self.winfo_ismapped() and _time.monotonic() < deadline:
                try:
                    self.update()
                except tk.TclError:
                    break
                _time.sleep(0.02)
        except Exception:  # noqa: BLE001 - showing is best effort
            log.debug("could not show the main window", exc_info=True)

    def _ensure_window_shown(self) -> None:
        if self._closing:
            return
        try:
            state = self.state()
        except Exception:  # noqa: BLE001
            return
        if state == "withdrawn":
            log.warning("main window was left withdrawn - showing it again")
            try:
                self.deiconify()
                self.lift()
            except Exception:  # noqa: BLE001
                log.debug("could not re-show the main window", exc_info=True)

    def get_settings(self):
        return self.settings

    def _ensure_download_folder(self) -> str:
        configured = self.settings.download_folder
        folder = config.resolve_download_folder(configured)
        if config.folder_is_usable(folder):
            if not configured:
                self.settings["download_folder"] = str(folder)
                settings_module.save_settings(self.settings)
            return ""
        fallback = config.portable_download_folder()
        log.warning(
            "remembered download folder %s is not usable here - using %s",
            folder,
            fallback,
        )
        self.settings["download_folder"] = str(fallback)
        settings_module.save_settings(self.settings)
        return (
            "Saved download folder is unavailable — downloads now go to "
            f"{fallback}"
        )

    def _build_ui(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = Sidebar(self, self)
        self.sidebar.grid(row=0, column=0, sticky="ns")

        self._views["queue"] = MainView(self, self)
        self._views["history"] = HistoryView(self, self)
        self._views["settings"] = SettingsView(self, self)
        for view in self._views.values():
            view.place(relx=0.0, rely=0.0, relwidth=1.0, relheight=1.0)
            view.place_forget()

        self.toast = Toast(self)
        self.thumb_loader = self._make_thumb_loader()
        self._restore_geometry()
        self.show_view("queue")

    def _make_thumb_loader(self):
        from metube.ui.widgets import ThumbnailLoader

        return ThumbnailLoader(self.events, size=(120, 68))

    # ------------------------------------------------------------------
    # drag & drop links onto the window
    # ------------------------------------------------------------------
    def _setup_drag_and_drop(self) -> None:
        try:
            from types import MethodType

            from tkinterdnd2 import DND_FILES, DND_TEXT, TkinterDnD

            TkinterDnD._require(self)
            # tkinterdnd2 patches drop_target_register onto tkinter.BaseWidget,
            # but ctk.CTk derives from tkinter.Tk (Misc + Wm), which is not a
            # BaseWidget - so the root never gets the method. Bind the wrapper's
            # implementation to this instance; it only needs self._w (".").
            if not hasattr(self, "drop_target_register"):
                self.drop_target_register = MethodType(
                    TkinterDnD.DnDWrapper.drop_target_register, self
                )
            self.drop_target_register(DND_FILES, DND_TEXT)
            # tkinter.Event carries no ``data`` attribute on Python 3.15 (a
            # virtual event's payload is only reachable as the %D substitution),
            # so bind through Tcl and take the dropped text from %D directly.
            self._dnd_command = self.register(self._on_drop)
            self.tk.call("bind", self._w, "<<Drop>>", f"{self._dnd_command} %D")
            self._dnd_ok = True
            log.info("drag & drop enabled (tkdnd)")
        except Exception as exc:  # noqa: BLE001 - optional dependency
            self._dnd_ok = False
            log.warning("drag & drop unavailable: %s", exc)

    def _on_drop(self, data: str) -> None:
        """Handle <<Drop>>: ``data`` is the raw %D payload (text or file list)."""
        if not data:
            return
        try:
            tokens = [str(token).strip() for token in self.tk.splitlist(data)]
        except Exception:  # noqa: BLE001 - plain text, not a Tcl list
            tokens = [data.strip()]

        # The payload is a Tcl list: one element per dropped target.  A file
        # path may contain spaces, so the elements must never be joined back
        # into a string and re-split on whitespace - that queued one junk item
        # per path fragment.  Only real links are passed on; a dropped file
        # path is not a link.
        links: list[str] = []
        dropped_files = 0
        for token in tokens:
            if not token:
                continue
            if token.lower().startswith(("http://", "https://", "www.")):
                links.append(token)
            elif utils.extract_video_id(token):
                links.append(token)
            elif Path(token).is_file():
                dropped_files += 1
                log.info("ignored dropped file (not a link): %s", token)
        if links:
            self.add_links_from_text("\n".join(links))
        elif dropped_files:
            self.show_toast(
                "Dropped files are not links - drag a YouTube URL instead", 5000
            )

    # ------------------------------------------------------------------
    # system tray (optional)
    # ------------------------------------------------------------------
    def _setup_tray(self) -> None:
        try:
            import pystray
            from PIL import Image as PILImage
        except Exception:  # noqa: BLE001 - optional dependency
            log.info("pystray unavailable - tray icon disabled")
            return
        try:
            icon_path = config.resource_path("assets/icons/tray.png")
            if not icon_path.exists():
                log.info("tray icon asset missing - tray disabled")
                return
            image = PILImage.open(icon_path)

            def show_hide(_icon=None, _item=None):
                self.events.put({"type": "tray_toggle"})

            def pause_resume(_icon=None, _item=None):
                self.events.put({"type": "tray_pause"})

            def quit_app(_icon=None, _item=None):
                self.events.put({"type": "tray_quit"})

            menu = pystray.Menu(
                pystray.MenuItem("Show / Hide window", show_hide, default=True),
                pystray.MenuItem("Pause / Resume queue", pause_resume),
                pystray.MenuItem("Quit MeTube", quit_app),
            )
            self._tray = pystray.Icon("MeTube", image, "MeTube", menu)
            self._tray.run_detached()
            log.info("tray icon running")
        except Exception:  # noqa: BLE001
            self._tray = None
            log.info("tray icon could not start", exc_info=True)

    def _stop_tray(self) -> None:
        if self._tray is not None:
            try:
                self._tray.stop()
            except Exception:  # noqa: BLE001
                pass
            self._tray = None

    # ==================================================================
    # startup
    # ==================================================================
    def _maybe_first_run(self) -> None:
        if settings_module.settings_exist() and not self.settings.get("first_run", False):
            log.info(
                "settings found at %s — skipping first-run dialog",
                config.settings_path(),
            )
            return
        suggested = config.default_download_folder()
        if not config.folder_is_usable(suggested):
            suggested = config.portable_download_folder()
            log.warning("default download folder unusable - suggesting %s", suggested)
        log.info("first run detected — showing folder picker")
        dialog = FirstRunDialog(self, suggested)
        self.wait_window(dialog)
        folder = config.resolve_download_folder(dialog.result or suggested)
        if not config.folder_is_usable(folder):
            log.warning("chosen folder %s is unusable; using %s", folder, suggested)
            folder = suggested
        self.settings["download_folder"] = str(folder)
        self.settings["first_run"] = False
        settings_module.save_settings(self.settings)
        self._sync_folder_label()
        log.info("first run complete; download folder = %s", folder)

    def _maybe_restore(self) -> None:
        items = store.load_queue()
        if not items:
            return
        # Requeue before building ``pending``: a failed item is terminal for
        # _is_done(), so filtering first would hide it and the retry would never
        # happen.  Requeued items are ordinary queued items from here on.
        retried = 0
        if bool(self.settings.get("auto_retry_on_launch", False)):
            for item in items:
                if item.status.startswith("Failed"):
                    item.status = STATUS_QUEUED
                    item.failure_reason = ""
                    retried += 1
            if retried:
                log.info("auto-retry: re-queued %s failed item(s)", retried)

        pending = [i for i in items if not _is_done(i)]
        if pending:
            dialog = RestoreSessionDialog(self, len(pending), retried)
            self.wait_window(dialog)
            if not dialog.result:
                store.clear_queue()
                log.info("queue snapshot cleared by user")
                return
        for item in items:
            self.queue_manager.add_item(item)
        log.info("restored %s queue items", len(items))

    def _startup_tasks(self) -> None:
        if not self.autostart:
            return
        self.queue_manager.start()
        self.metadata.start()
        keepawake.set_enabled(bool(self.settings.get("keep_awake", True)))
        if self._folder_notice:
            log.warning("%s", self._folder_notice)
            self.show_toast(self._folder_notice, duration=6000)
            self._folder_notice = ""

        if binaries.is_complete():
            self._set_engine_ready(True)
            threading.Thread(
                target=self._validate_engine_async, name="EngineValidate", daemon=True
            ).start()
            self._maybe_offer_js_runtime()
        else:
            log.warning("engine binaries incomplete at startup — bootstrapping")
            self._start_bootstrap()

        if self.settings.get("auto_update_ytdlp", True):
            self._maybe_daily_update()

    def _maybe_daily_update(self) -> None:
        today = _dt.date.today().isoformat()
        last = str(self.settings.get("last_ytdlp_check", "") or "")
        if last == today:
            log.info("yt-dlp already checked today (%s) - skipping", today)
            return
        self._run_updater(manual=False)

    def _validate_engine_async(self) -> None:
        results = binaries.validate_all()
        failed = [name for name, (ok, _) in results.items() if not ok]
        self.events.put(
            {
                "type": "engine_validated",
                "failed": failed,
                "results": {k: v[1] for k, v in results.items()},
            }
        )

    def _cookies_configured(self) -> bool:
        return str(self.settings.get("cookies_browser") or "None") not in ("", "None")

    def _start_js_runtime_bootstrap(self) -> None:
        """Download deno in the background, reporting progress as it goes."""
        log.warning(
            "cookies are configured and no JavaScript runtime is installed - "
            "downloading deno (~100 MB) so the cookie clients can be used"
        )
        self.show_toast("Downloading deno, the JavaScript runtime that cookies "
                        "need (~100 MB)…", 6000)
        last = [""]

        def _progress(text: str) -> None:
            # One event per distinct status/percent, not per 256 KB chunk.
            if text == last[0]:
                return
            last[0] = text
            self.events.put({"type": "js_runtime_status", "text": text})

        binaries.bootstrap_js_runtime(
            on_progress=_progress,
            on_done=lambda ok, message: self.events.put(
                {"type": "js_runtime_done", "ok": ok, "message": message}
            ),
        )

    def _start_bootstrap(self) -> None:
        self._set_engine_ready(False, "Preparing engine…")
        binaries.bootstrap(
            on_progress=lambda text: self.events.put(
                {"type": "bootstrap_status", "text": text}
            ),
            on_done=lambda ok, message: self.events.put(
                {"type": "bootstrap_done", "ok": ok, "message": message}
            ),
        )

    def _set_engine_ready(self, ready: bool, hint: str = "") -> None:
        self.engine_ready = ready
        try:
            self._views["queue"].add_button.configure(
                state="normal" if ready else "disabled",
                text="Add to Queue" if ready else "Preparing engine…",
            )
            self._views["queue"].engine_hint.configure(text=hint)
        except Exception:  # noqa: BLE001
            log.debug("engine hint update failed", exc_info=True)

    # ==================================================================
    # updater
    # ==================================================================
    def _run_updater(self, manual: bool) -> None:
        if self._updater_running:
            if manual:
                self.show_toast("An update check is already running")
            return
        self._updater_running = True
        if manual:
            self.show_toast("Checking for yt-dlp updates…")

        def on_status(text: str) -> None:
            self.events.put({"type": "updater_status", "text": text})

        def on_done(ok: bool, message: str) -> None:
            self.events.put(
                {"type": "updater_done", "ok": ok, "message": message, "manual": manual}
            )

        updater.run_update(on_status, on_done, manual=manual)

    def check_updates_now(self) -> None:
        self._run_updater(manual=True)

    def _on_updater_done(self, event: dict) -> None:
        self._updater_running = False
        ok = bool(event.get("ok"))
        message = str(event.get("message") or "")
        # Record the daily check regardless of outcome.
        self.settings["last_ytdlp_check"] = _dt.date.today().isoformat()
        if event.get("manual") or (ok and "up to date" not in message.lower()):
            settings_module.save_settings(self.settings)
        if event.get("manual"):
            if message:
                messagebox.showinfo("MeTube — yt-dlp update", message)
        elif ok and message and "up to date" not in message.lower():
            self.show_toast(message, 5000)
        log.info("yt-dlp updater finished: %s", message[:300])
        if self._current_view == "settings":
            self._views["settings"]._refresh_versions()

    # ==================================================================
    # views
    # ==================================================================
    def show_view(self, name: str) -> None:
        for key, frame in self._views.items():
            if key == name:
                frame.place(relx=0.0, rely=0.0, relwidth=1.0, relheight=1.0)
                self._animate_view_in(frame)
            else:
                frame.place_forget()
        self._current_view = name
        if name == "history":
            self._views["history"].refresh()
        elif name == "settings":
            self._views["settings"].refresh()
        self.sidebar.set_active(name)
        self._update_counts_ui(self.queue_manager.counts())

    def _animate_view_in(self, frame) -> None:
        """Subtle rise-in: offset the placed view by a few px and settle.

        Steps are guarded by the current-view name so a late animation tick
        can never re-place a view that has since been forgotten.
        """
        name = self._current_view
        try:
            frame.place_configure(y=10)
            steps = (6, 3, 0)
            delay = 24

            def step(index=0) -> None:
                if self._current_view != name or self._closing:
                    return
                if index >= len(steps):
                    frame.place_configure(y=0)
                    return
                frame.place_configure(y=steps[index])
                self._anim_job = self.after(delay, lambda: step(index + 1))

            step()
        except Exception:  # noqa: BLE001
            frame.place_configure(y=0)

    def show_toast(self, text: str, duration: int = 3200) -> None:
        try:
            self.toast.show(text, duration)
        except Exception:  # noqa: BLE001
            log.debug("toast failed", exc_info=True)

    # ==================================================================
    # dropdown sync
    # ==================================================================
    def _sync_main_dropdowns(self) -> None:
        try:
            self._views["queue"].sync_dropdowns()
        except Exception:  # noqa: BLE001
            log.debug("dropdown sync failed", exc_info=True)

    def download_folder_path(self) -> Path:
        return config.resolve_download_folder(self.settings.download_folder)

    def _sync_folder_label(self) -> None:
        folder = str(self.download_folder_path())
        subfolders = bool(self.settings.get("download_subfolders", True))
        shown = folder + ("/<format>" if subfolders else "")
        if len(shown) > 64:
            shown = "…" + shown[-63:]
        try:
            self._views["queue"].folder_label.configure(text=f"Saving to  {shown}")
        except (tk.TclError, AttributeError):
            log.debug("could not update the folder label", exc_info=True)

    def open_download_folder(self) -> None:
        folder = self.download_folder_path()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            utils.open_file(folder)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("MeTube", f"Could not open the download folder:\n{exc}")

    def on_format_change(self, _value=None) -> None:
        self._views["queue"].sync_chips()

    # ==================================================================
    # adding links
    # ==================================================================
    def add_links(self) -> None:
        if not self.engine_ready:
            self.show_toast("Engine is still preparing…")
            return
        raw = self._views["queue"].input_box.get_input()
        if not raw.strip():
            return
        self._views["queue"].input_box.clear_input()
        self.add_links_from_text(raw)

    def add_links_from_text(self, text: str) -> None:
        if not self.engine_ready:
            self.show_toast("Engine is still preparing…")
            return
        links = utils.split_links(text)
        if not links:
            return

        existing = {i.video_id for i in self.queue_manager.snapshot() if i.video_id}
        archive_skip = 0
        if bool(self.settings.get("archive_enabled", False)):
            archive = store.load_archive()
        else:
            archive = set()

        added = 0
        playlists = 0
        queue_view = self._views["queue"]
        for link in links:
            if utils.is_playlist_url(link):
                self._expand_playlist(link)
                playlists += 1
                continue
            video_id = utils.extract_video_id(link)
            if video_id and video_id in existing:
                continue
            if video_id and video_id in archive:
                archive_skip += 1
                continue
            item = QueueItem(
                url=utils.canonical_url(video_id) if video_id else link,
                fmt=queue_view.get_format(),
                quality=queue_view.get_quality(),
                video_id=video_id,
            )
            self.queue_manager.add_item(item)
            if video_id:
                existing.add(video_id)
            self.metadata.submit(item.id, item.url)
            added += 1

        if added:
            self.show_toast(f"Added {added} item{'s' if added != 1 else ''} to the queue")
        elif archive_skip:
            self.show_toast(
                f"Skipped {archive_skip} already-downloaded "
                f"item{'s' if archive_skip != 1 else ''} (archive)"
            )
        elif not playlists:
            self.show_toast("Those links are already in the queue")

    def _expand_playlist(self, url: str) -> None:
        def worker() -> None:
            try:
                settings = self.settings.as_dict()
                ids = downloader.expand_playlist(url, settings=settings)
                self.events.put({"type": "playlist_expanded", "url": url, "ids": ids})
            except Exception as exc:  # noqa: BLE001
                self.events.put(
                    {"type": "playlist_failed", "url": url, "error": str(exc)}
                )

        threading.Thread(target=worker, name="PlaylistExpand", daemon=True).start()

    # ==================================================================
    # queue actions
    # ==================================================================
    def on_start_queue(self) -> None:
        if not self.engine_ready:
            self.show_toast("Engine is still preparing…")
            return
        self.queue_manager.start_queue()
        self._update_counts_ui(self.queue_manager.counts())

    def commit_reorder(self, order: list[str]) -> None:
        self.queue_manager.reorder_queue(order)

    def on_pause(self) -> None:
        self.queue_manager.pause_all()
        self._update_pause_button()

    def on_resume(self) -> None:
        self.queue_manager.resume_all()
        self._update_pause_button()

    def on_toggle_pause(self) -> None:
        if self.queue_manager.is_paused():
            self.on_resume()
        else:
            self.on_pause()

    def on_cancel(self, item_id: str) -> None:
        self.queue_manager.cancel_item(item_id)

    def on_dismiss(self, item_id: str) -> None:
        self.queue_manager.remove_item(item_id)

    def on_retry(self, item_id: str) -> None:
        self.queue_manager.retry_item(item_id)

    def on_cancel_all(self) -> None:
        self.queue_manager.cancel_all()
        self._update_pause_button()

    def on_clear_completed(self) -> None:
        self.queue_manager.clear_completed()

    def on_show_in_folder(self, item) -> None:
        self._reveal(item.file_path)

    def on_open_file(self, item) -> None:
        if not item.file_path or not Path(item.file_path).exists():
            messagebox.showinfo(
                "MeTube", "File location unknown — check your download folder"
            )
            return
        try:
            utils.open_file(item.file_path)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("MeTube", f"Could not open the file:\n{exc}")

    def _reveal(self, file_path: str) -> None:
        if not file_path or not Path(file_path).exists():
            messagebox.showinfo(
                "MeTube", "File location unknown — check your download folder"
            )
            return
        try:
            utils.open_in_explorer(file_path)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("MeTube", f"Could not open the folder:\n{exc}")

    # ==================================================================
    # settings actions
    # ==================================================================
    def apply_settings(self, values: dict) -> bool:
        cookies_were = str(self.settings.get("cookies_browser", "None"))
        for key, value in values.items():
            self.settings[key] = value
        folder = config.resolve_download_folder(self.settings.download_folder)
        accepted = config.folder_is_usable(folder)
        if accepted:
            self.settings["download_folder"] = str(folder)
        else:
            fallback = config.portable_download_folder()
            log.warning(
                "chosen download folder %s is not usable here - using %s",
                folder,
                fallback,
            )
            self.settings["download_folder"] = str(fallback)
        self.settings["first_run"] = False
        # Turning cookies on is the go-ahead for the runtime download: waiting
        # for the next launch would just fail the first cookie download.
        start_runtime = (
            cookies_were == "None"
            and self._cookies_configured()
            and not binaries.has_js_runtime()
        )
        if start_runtime:
            self.settings["js_runtime_state"] = "accepted"
        settings_module.save_settings(self.settings)
        keepawake.set_enabled(bool(self.settings.get("keep_awake", True)))
        self.queue_manager.refresh_settings()
        self._sync_main_dropdowns()
        self._sync_folder_label()
        log.info("settings saved; download folder = %s", self.settings.download_folder)
        if start_runtime:
            self._start_js_runtime_bootstrap()
        return accepted

    def reset_settings(self) -> None:
        if not messagebox.askyesno(
            "MeTube",
            "Reset all settings to defaults?\n\nThe folder picker will appear on the "
            "next launch.",
        ):
            return
        settings_module.reset_for_first_run()
        self.settings = settings_module.load_settings()
        self.settings["first_run"] = True
        self._sync_main_dropdowns()
        self._views["settings"].refresh()
        self.show_view("queue")
        self.show_toast("Settings reset — the picker appears on next launch")

    def open_logs_folder(self) -> None:
        folder = config.logs_dir()
        folder.mkdir(parents=True, exist_ok=True)
        try:
            utils.open_file(folder)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("MeTube", f"Could not open logs folder:\n{exc}")

    def redownload_components(self) -> None:
        extra = (
            " and the JavaScript runtime used for browser cookies"
            if self._cookies_configured()
            else ""
        )
        if not messagebox.askyesno(
            "MeTube", f"Re-download yt-dlp and ffmpeg{extra} into the data folder?"
        ):
            return
        self._start_bootstrap()

    # ==================================================================
    # event pump
    # ==================================================================
    def _poll_events(self) -> None:
        if self._closing:
            return
        if single_instance.poll_signal():
            self._on_second_instance()
        processed = 0
        while processed < EVENTS_PER_TICK:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            try:
                self._handle_event(event)
            except Exception:  # noqa: BLE001 - one bad event must not kill the UI
                log.exception("event handler failed: %s", event.get("type"))
            processed += 1
        self._poll_job = self.after(100, self._poll_events)

    def _handle_event(self, event: dict) -> None:
        handler = {
            "item_added": self._on_item_added,
            "item_updated": self._on_item_updated,
            "item_metadata": self._on_item_metadata,
            "item_removed": self._on_item_removed,
            "queue_changed": lambda e: self._update_counts_ui(e["counts"]),
            "queue_reordered": self._on_queue_reordered,
            "queue_finished": self._on_queue_finished,
            "engine_state": lambda e: self._update_counts_ui(
                self.queue_manager.counts()
            ),
            "thumb_ready": self._on_thumb_ready,
            "playlist_expanded": self._on_playlist_expanded,
            "playlist_failed": lambda e: self.show_toast(
                f"Could not read playlist: {e['error'][:80]}"
            ),
            "bootstrap_status": lambda e: self._set_engine_ready(False, e["text"]),
            "bootstrap_done": self._on_bootstrap_done,
            "js_runtime_done": self._on_js_runtime_done,
            "js_runtime_status": self._on_js_runtime_status,
            "engine_validated": self._on_engine_validated,
            "updater_status": lambda e: self._set_engine_hint(e["text"]),
            "updater_done": self._on_updater_done,
            "tray_toggle": lambda e: self._tray_toggle(),
            "tray_pause": lambda e: self.on_toggle_pause(),
            "tray_quit": lambda e: self._on_close(force=True),
        }.get(event.get("type"))
        if handler is not None:
            handler(event)

    def _set_engine_hint(self, text: str) -> None:
        try:
            self._views["queue"].engine_hint.configure(text=text)
        except Exception:  # noqa: BLE001
            pass

    def _on_item_added(self, event: dict) -> None:
        item = QueueItem.from_dict(event["item"])
        queue_view = self._views["queue"]
        self._ensure_card(item, queue_view)
        self._update_empty_state()
        self._update_counts_ui(self.queue_manager.counts())

    def _ensure_card(self, item: QueueItem, queue_view) -> None:
        card = queue_view.ensure_card(item, self.cards)
        if item.thumbnail:
            self._request_thumbnail(item, card)

    def _request_thumbnail(self, item: QueueItem, card) -> None:
        cached = self._thumb_images.get(item.thumbnail)
        if cached is not None:
            card.set_thumbnail(cached)
            return
        self.thumb_loader.request(item.id, item.thumbnail)

    def _on_item_updated(self, event: dict) -> None:
        fields = dict(event["fields"])
        item_id = fields.pop("id")
        item = self.queue_manager.find(item_id)
        if item is None:
            return
        for key, value in fields.items():
            setattr(item, key, value)
        card = self.cards.get(item_id)
        if card is not None:
            card.item = item
            card.refresh()
        self._update_counts_ui(self.queue_manager.counts())

    def _on_item_metadata(self, event: dict) -> None:
        fields = dict(event["fields"])
        item_id = fields.pop("id")
        item = self.queue_manager.find(item_id)
        if item is None:
            return
        for key, value in fields.items():
            setattr(item, key, value)
        card = self.cards.get(item_id)
        if card is None:
            return
        card.item = item
        card.refresh()
        if item.thumbnail:
            self._request_thumbnail(item, card)

    def _on_item_removed(self, event: dict) -> None:
        self._views["queue"].remove_card(event["id"], self.cards)
        self._update_empty_state()
        self._update_counts_ui(self.queue_manager.counts())

    def _on_queue_reordered(self, event: dict) -> None:
        self._views["queue"].regrid(self.cards, event.get("order"))

    def _on_queue_finished(self, event: dict) -> None:
        completed = int(event.get("completed", 0))
        failed = int(event.get("failed", 0))
        notify.queue_finished(
            completed,
            failed,
            enabled=bool(self.settings.get("finish_notification", True)),
        )
        sound.play_finish_chime(enabled=bool(self.settings.get("finish_sound", True)))
        self.show_toast(
            f"Queue finished: {completed} completed, {failed} failed.", 5000
        )
        self._update_pause_button()

    def _maybe_offer_js_runtime(self) -> None:
        """Ask once about (or reuse an earlier answer for) the deno download."""
        installed = binaries.has_js_runtime()
        state = str(self.settings.get("js_runtime_state", "unset") or "unset")
        action = js_runtime_action(self._cookies_configured(), installed, state)
        if action == JS_RUNTIME_SKIP:
            log.info(
                "cookie support: no runtime download at launch "
                "(state=%s, installed=%s)",
                state,
                installed,
            )
            return
        if action == JS_RUNTIME_ASK:
            if not messagebox.askyesno(
                "MeTube — cookie support",
                "Browser cookies need the deno JavaScript runtime (about 100 MB) "
                "to solve YouTube's challenge.\n\nDownload it now? You can also "
                "retry later from Settings → Re-download engine.",
            ):
                self.settings["js_runtime_state"] = "declined"
                settings_module.save_settings(self.settings)
                log.info("cookie support: download declined - not asking again")
                self._refresh_cookie_note()
                return
            self.settings["js_runtime_state"] = "accepted"
            settings_module.save_settings(self.settings)
        self._start_js_runtime_bootstrap()

    def _refresh_cookie_note(self) -> None:
        """Re-read the runtime state shown under Settings -> Cookies."""
        try:
            self._views["settings"].update_cookie_note()
        except Exception:  # noqa: BLE001 - the note is cosmetic
            log.debug("cookie note refresh failed", exc_info=True)

    def _on_js_runtime_status(self, event: dict) -> None:
        try:
            self._views["settings"].set_cookie_download(str(event.get("text") or ""))
        except Exception:  # noqa: BLE001 - the note is cosmetic
            log.debug("cookie progress update failed", exc_info=True)

    def _on_js_runtime_done(self, event: dict) -> None:
        try:
            self._views["settings"].set_cookie_download("")
        except Exception:  # noqa: BLE001
            log.debug("cookie progress clear failed", exc_info=True)
        if event.get("ok"):
            self.settings["js_runtime_state"] = "accepted"
            settings_module.save_settings(self.settings)
            log.info("cookie support ready: JavaScript runtime installed")
            self._refresh_cookie_note()
            self.show_toast("Cookie support ready")
            return
        # A failed download is not retried on the next launch; Re-download
        # engine is the explicit way to try again.
        self.settings["js_runtime_state"] = "failed"
        settings_module.save_settings(self.settings)
        log.error("JavaScript runtime download failed: %s", event.get("message"))
        self._refresh_cookie_note()
        self.show_toast(
            "Cookie support could not be installed - untick Settings → Cookies, "
            "or retry Re-download engine",
            7000,
        )

    def _on_bootstrap_done(self, event: dict) -> None:
        if event.get("ok"):
            self._set_engine_ready(True)
            self.show_toast("Engine ready")
            log.info("engine bootstrap succeeded")
            if self._cookies_configured() and not binaries.has_js_runtime():
                # The user just asked for a re-download, so no second prompt.
                self.settings["js_runtime_state"] = "accepted"
                settings_module.save_settings(self.settings)
                self._start_js_runtime_bootstrap()
            return
        self._set_engine_ready(False, "Engine unavailable")
        log.error("engine bootstrap failed: %s", event.get("message"))
        messagebox.showerror(
            "MeTube — engine missing",
            "MeTube could not download its engine files.\n\n"
            f"Reason: {event.get('message') or 'unknown'}\n\n"
            f"{binaries.MANUAL_INSTRUCTIONS}",
        )

    def _on_engine_validated(self, event: dict) -> None:
        failed = event.get("failed") or []
        if failed:
            log.error("engine validation failed for %s — bootstrapping", failed)
            self.show_toast("Engine files look damaged — re-downloading")
            self._start_bootstrap()
        else:
            log.info("engine validation passed: %s", event.get("results"))

    def _on_playlist_expanded(self, event: dict) -> None:
        ids = event.get("ids") or []
        queue_view = self._views["queue"]
        existing = {i.video_id for i in self.queue_manager.snapshot() if i.video_id}
        archive = (
            store.load_archive()
            if bool(self.settings.get("archive_enabled", False))
            else set()
        )
        added = 0
        skipped = 0
        for video_id in ids:
            if video_id in existing:
                continue
            if video_id in archive:
                skipped += 1
                continue
            item = QueueItem(
                url=utils.canonical_url(video_id),
                fmt=queue_view.get_format(),
                quality=queue_view.get_quality(),
                video_id=video_id,
            )
            self.queue_manager.add_item(item)
            existing.add(video_id)
            self.metadata.submit(item.id, item.url)
            added += 1
        message = f"Added {added} videos from playlist"
        if skipped:
            message += f" ({skipped} skipped by archive)"
        self.show_toast(message)

    def _on_thumb_ready(self, event: dict) -> None:
        image = event.get("image")
        if image is None:
            return
        try:
            from customtkinter import CTkImage

            ctk_image = CTkImage(light_image=image, size=image.size)
        except Exception:  # noqa: BLE001
            return
        self._thumb_images[event.get("path") or event["id"]] = ctk_image
        card = self.cards.get(event["id"])
        if card is not None:
            card.set_thumbnail(ctk_image)

    def _tray_toggle(self) -> None:
        try:
            if self.state() == "withdrawn":
                self.deiconify()
                self.lift()
            else:
                self.withdraw()
        except tk.TclError:
            pass

    def _on_second_instance(self) -> None:
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
            self.attributes("-topmost", True)
            self._topmost_job = self.after(
                400, lambda: self.attributes("-topmost", False)
            )
        except tk.TclError:
            pass

    # ==================================================================
    # cards / counts
    # ==================================================================
    def _update_empty_state(self) -> None:
        self._views["queue"].set_empty_state(not self.cards)

    def _update_counts_ui(self, counts: dict) -> None:
        try:
            self._views["queue"].update_stats(
                counts, self.queue_manager.aggregate_speed()
            )
            self._sync_folder_label()
        except Exception:  # noqa: BLE001
            log.debug("counts update failed", exc_info=True)

    def _update_pause_button(self) -> None:
        self._update_counts_ui(self.queue_manager.counts())

    # ==================================================================
    # shutdown
    # ==================================================================
    def _save_geometry(self) -> None:
        try:
            if bool(self.settings.get("remember_window", True)):
                self.settings["window_geometry"] = self.geometry()
                settings_module.save_settings(self.settings)
        except Exception:  # noqa: BLE001
            log.debug("could not save geometry", exc_info=True)

    def _on_close(self, force: bool = False) -> None:
        if self._closing:
            return
        counts = self.queue_manager.counts()
        busy = counts.get("active", 0) > 0 or counts.get("pending", 0) > 0
        if busy and not force:
            if not messagebox.askyesno(
                "MeTube",
                "Downloads are still running. Quit anyway?\n\n"
                "The queue will be saved and can be restored next launch.",
            ):
                return
        self._closing = True
        log.info("shutting down")
        self._save_geometry()
        try:
            self.queue_manager.shutdown()
        except Exception:  # noqa: BLE001
            log.exception("queue shutdown failed")
        try:
            store.save_queue(self.queue_manager.snapshot())
        except Exception:  # noqa: BLE001
            log.exception("queue snapshot failed")
        try:
            self.metadata.stop()
        except Exception:  # noqa: BLE001
            pass
        self._stop_tray()
        keepawake.release()
        single_instance.cleanup()
        self._cancel_timers()
        self.destroy()

    def _cancel_timers(self) -> None:
        """Cancel our own timers so they cannot fire on a destroyed widget.

        customtkinter's loop timers are deliberately left alone: CTk.destroy()
        deletes their commands itself, and cancelling them here made it raise
        "can't delete Tcl command".
        """
        for job in (self._poll_job, self._topmost_job, self._anim_job):
            if not job:
                continue
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        self._poll_job = self._topmost_job = self._anim_job = None

    # ------------------------------------------------------------------
    def report_callback_exception(self, exc_type, exc_value, exc_tb) -> None:
        text = logger.log_crash("tk callback", exc_value)
        log.error("tk callback error:\n%s", text)


def _is_done(item: QueueItem) -> bool:
    return (
        item.status == STATUS_COMPLETED
        or item.status.startswith("Failed")
        or item.status == "Cancelled"
    )


JS_RUNTIME_SKIP = "skip"
JS_RUNTIME_ASK = "ask"
JS_RUNTIME_DOWNLOAD = "download"


def js_runtime_action(cookies_on: bool, installed: bool, state: str) -> str:
    """What to do about the deno runtime at launch.

    The ~100 MB download is asked about once.  A decline, or a failed download,
    is remembered: the next launch stays silent and only "Re-download engine"
    (which sets the state back to accepted) tries again.
    """
    if not cookies_on or installed:
        return JS_RUNTIME_SKIP
    if state in ("declined", "failed"):
        return JS_RUNTIME_SKIP
    if state == "unset":
        return JS_RUNTIME_ASK
    return JS_RUNTIME_DOWNLOAD


# ======================================================================
# entry point
# ======================================================================
def _set_dpi_awareness() -> None:
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:  # noqa: BLE001
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:  # noqa: BLE001
                pass


def main() -> int:
    _set_dpi_awareness()
    fonts.ensure_fonts()
    logger.setup_logging()
    logger.install_excepthooks()

    if not single_instance.acquire():
        log.info("another instance is already running — signalling it")
        single_instance.signal_existing_instance()
        return 0

    app = App()
    app.mainloop()
    log.info("MeTube exited cleanly")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException as exc:  # noqa: BLE001 - last line of defence
        body = logger.log_crash("__main__", exc)
        logger._message_box(
            "MeTube could not start",
            "MeTube hit an unexpected error and had to stop.\n\n"
            f"Details were written to:\n{config.crash_log_path()}\n\n"
            + body.strip().splitlines()[-1][:500],
        )
        raise SystemExit(1)
