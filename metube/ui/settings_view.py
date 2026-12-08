"""Settings screen: grouped sections with a left section-nav (Ember design)."""

from __future__ import annotations

import logging
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

from .. import theme
from .. import binaries
from ..models import QUALITIES
from ..settings import COOKIE_BROWSERS, COOKIE_LABELS
from ..theme import (
    ACCENT,
    BORDER,
    CARD,
    FONT_BODY,
    FONT_BUTTON,
    FONT_HEADING,
    FONT_SMALL,
    FONT_TINY,
    INPUT,
    MUTED,
    TEXT,
)
from .widgets import GradientButton, ghost_button

log = logging.getLogger("metube.ui.settings")

SECTIONS = (
    ("downloads", "Downloads"),
    ("engine", "Engine & Updates"),
    ("features", "Features"),
    ("appearance", "Appearance"),
    ("advanced", "Advanced"),
)


class SettingsView(ctk.CTkFrame):
    def __init__(self, master, app) -> None:
        super().__init__(master, fg_color=theme.BG)
        self.app = app
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=24, pady=(18, 8))
        ctk.CTkLabel(header, text="Settings", font=(theme.FONT_FAMILY, 20, "bold"),
                     text_color=TEXT).pack(side="left")

        # Left section nav
        nav = ctk.CTkFrame(self, fg_color="transparent", width=150)
        nav.grid(row=1, column=0, sticky="ns", padx=(24, 6), pady=(0, 8))
        nav.grid_propagate(False)
        self._nav_buttons: dict[str, ctk.CTkButton] = {}
        for key, label in SECTIONS:
            button = ctk.CTkButton(
                nav, text=label, command=lambda k=key: self._scroll_to(k),
                width=140, height=34, font=FONT_SMALL, corner_radius=8,
                fg_color="transparent", hover_color=theme.CARD_HOVER,
                text_color=MUTED, anchor="w",
            )
            button.pack(pady=2)
            self._nav_buttons[key] = button

        # Scrollable content
        self._body = ctk.CTkScrollableFrame(self, fg_color=theme.BG)
        self._body.grid(row=1, column=1, sticky="nsew", padx=(6, 24), pady=(0, 8))
        self._body.grid_columnconfigure(0, weight=1)

        self._section_frames: dict[str, ctk.CTkFrame] = {}
        for key, _label in SECTIONS:
            frame = ctk.CTkFrame(self._body, fg_color="transparent")
            frame.grid(row=len(self._section_frames), column=0, sticky="ew", pady=(0, 14))
            frame.grid_columnconfigure(0, weight=1)
            self._section_frames[key] = frame

        self._build_downloads(self._section_frames["downloads"])
        self._build_engine(self._section_frames["engine"])
        self._build_features(self._section_frames["features"])
        self._build_appearance(self._section_frames["appearance"])
        self._build_advanced(self._section_frames["advanced"])

        save_row = ctk.CTkFrame(self._body, fg_color="transparent")
        save_row.grid(row=len(SECTIONS), column=0, sticky="ew", pady=(4, 16))
        self._save_button = GradientButton(
            save_row, text="Save settings", command=self._save, width=170, height=40
        )
        self._save_button.pack(side="right")

    # ------------------------------------------------------------------
    # section builders
    # ------------------------------------------------------------------
    def _card(self, section: ctk.CTkFrame, title: str) -> tuple:
        card = ctk.CTkFrame(section, fg_color=CARD, corner_radius=12,
                            border_width=1, border_color=BORDER)
        card.grid(sticky="ew")
        card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(card, text=title, font=FONT_HEADING, text_color=TEXT).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=18, pady=(14, 4)
        )
        row = {"index": 1}
        return card, row

    def _row(self, card, rows, label: str, description: str = "") -> int:
        index = rows["index"]
        ctk.CTkLabel(card, text=label, font=FONT_BODY, text_color=TEXT, anchor="w").grid(
            row=index, column=0, sticky="w", padx=18, pady=6
        )
        if description:
            ctk.CTkLabel(card, text=description, font=FONT_TINY, text_color=MUTED).grid(
                row=index + 1, column=0, sticky="w", padx=18, pady=(0, 4)
            )
            rows["index"] = index + 2
        else:
            rows["index"] = index + 1
        return index

    def _toggle_row(self, card, rows, label: str, description: str, variable) -> None:
        index = self._row(card, rows, label, description)
        switch = ctk.CTkSwitch(
            card, text="", variable=variable, onvalue=True, offvalue=False,
            progress_color=ACCENT, button_color="#D8D4CC", button_hover_color="#FFFFFF",
            width=48,
        )
        switch.grid(row=index, column=1, sticky="e", padx=18, pady=6)

    def _dropdown_row(self, card, rows, label: str, values, variable, width=210, command=None):
        index = self._row(card, rows, label)
        menu = ctk.CTkOptionMenu(
            card, values=list(values), variable=variable, width=width, height=32,
            font=FONT_SMALL, fg_color=INPUT, button_color="#26241B",
            button_hover_color="#33281A", text_color=TEXT,
            dropdown_fg_color="#26241B", dropdown_text_color=TEXT,
            dropdown_hover_color="#33281A", command=command,
        )
        menu.grid(row=index, column=1, sticky="e", padx=18, pady=6)
        return menu

    def _build_downloads(self, section) -> None:
        card, rows = self._card(section, "Downloads")

        self._folder_var = tk.StringVar()
        index = self._row(card, rows, "Download folder")
        holder = ctk.CTkFrame(card, fg_color="transparent")
        holder.grid(row=index, column=1, sticky="ew", padx=18, pady=6)
        holder.grid_columnconfigure(0, weight=1)
        self._folder_entry = ctk.CTkEntry(
            holder, textvariable=self._folder_var, state="readonly", font=FONT_SMALL,
            fg_color=INPUT, border_color=BORDER, text_color=MUTED, width=380,
        )
        self._folder_entry.grid(row=0, column=0, sticky="ew")
        ghost_button(holder, "Browse…", self._browse_folder, width=92, height=30).grid(
            row=0, column=1, padx=(8, 0)
        )

        self._subfolders_var = tk.BooleanVar(value=True)
        self._toggle_row(
            card, rows, "Per-format subfolders",
            "MP3/, M4A/, MP4/ folders inside the download folder",
            self._subfolders_var,
        )

        self._parallel_var = tk.StringVar(value="1")
        index = self._row(card, rows, "Parallel downloads",
                          "How many downloads run at once (1-4)")
        seg = ctk.CTkSegmentedButton(
            card, values=["1", "2", "3", "4"], command=self._parallel_var.set,
            font=FONT_SMALL, selected_color=ACCENT, selected_hover_color=ACCENT,
            unselected_color=INPUT, unselected_hover_color="#26241B",
            fg_color=INPUT, text_color=TEXT,
        )
        seg.set(self._parallel_var.get())
        seg.grid(row=index, column=1, sticky="e", padx=18, pady=6)
        self._parallel_segment = seg

        self._delay_min_var = tk.StringVar(value="3")
        self._delay_max_var = tk.StringVar(value="5")
        index = self._row(card, rows, "Anti-bot delay (seconds)",
                          "Randomised pause before each download starts")
        delay_row = ctk.CTkFrame(card, fg_color="transparent")
        delay_row.grid(row=index, column=1, sticky="e", padx=18, pady=6)
        self._delay_min_entry = ctk.CTkEntry(
            delay_row, textvariable=self._delay_min_var, width=56, height=30,
            font=FONT_SMALL, fg_color=INPUT, border_color=BORDER, text_color=TEXT,
        )
        self._delay_min_entry.pack(side="left")
        ctk.CTkLabel(delay_row, text="to", font=FONT_TINY, text_color=MUTED).pack(
            side="left", padx=6
        )
        self._delay_max_entry = ctk.CTkEntry(
            delay_row, textvariable=self._delay_max_var, width=56, height=30,
            font=FONT_SMALL, fg_color=INPUT, border_color=BORDER, text_color=TEXT,
        )
        self._delay_max_entry.pack(side="left")

        self._queue_mode_var = tk.StringVar(value="manual")
        self._queue_mode_labels = {
            "Start when I press Start": "manual",
            "Start automatically": "auto",
        }
        self._queue_mode_values = list(self._queue_mode_labels.keys())
        self._dropdown_row(
            card, rows, "When links are added",
            self._queue_mode_values,
            self._queue_mode_var, width=210,
        )

    def _build_engine(self, section) -> None:
        card, rows = self._card(section, "Engine & Updates")

        self._versions_label = ctk.CTkLabel(card, text="", font=FONT_SMALL, text_color=MUTED,
                                           anchor="w", justify="left")
        self._versions_label.grid(
            row=rows["index"], column=0, columnspan=2, sticky="w", padx=18, pady=(4, 8)
        )
        rows["index"] += 1

        self._auto_update_var = tk.BooleanVar(value=True)
        self._toggle_row(
            card, rows, "Auto-update yt-dlp",
            "Checks GitHub once a day; downloads and verifies the new build in the background",
            self._auto_update_var,
        )

        self._keep_awake_var = tk.BooleanVar(value=True)
        self._toggle_row(
            card, rows, "Keep the PC awake while downloading",
            "Holds an idle/sleep inhibitor until the queue goes idle",
            self._keep_awake_var,
        )

        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=rows["index"], column=0, columnspan=2, sticky="ew",
                     padx=18, pady=(8, 16))
        ghost_button(actions, "Check for updates now", self._check_update,
                     width=180, height=32).pack(side="left", padx=(0, 8))
        ghost_button(actions, "Re-download engine", self._redownload,
                     width=160, height=32).pack(side="left")

    def _build_features(self, section) -> None:
        self._cookies_menu_labels()
        card, rows = self._card(section, "Features")

        self._queue_mode_var2 = None  # queue mode lives in Downloads

        self._subtitles_var = tk.BooleanVar(value=False)
        self._toggle_row(
            card, rows, "Embed subtitles in MP4",
            "Soft subs inside the container, no extra files on disk",
            self._subtitles_var,
        )
        self._subtitle_langs_var = tk.StringVar(value="en")
        self._dropdown_row(
            card, rows, "Subtitle languages",
            ("en", "en,hi", "en,es", "en,fr", "en,de", "en,ja", "en,ko", "en,pt", "en,ru", "en,zh"),
            self._subtitle_langs_var, width=210,
        )

        self._cookies_var = tk.StringVar(value=COOKIE_LABELS["None"])
        self._dropdown_row(
            card, rows, "Browser cookies",
            [COOKIE_LABELS[browser] for browser in COOKIE_BROWSERS],
            self._cookies_var, width=210,
            command=lambda _label: self.update_cookie_note(),
        )
        # Cookie sessions need deno to solve YouTube's JavaScript challenge;
        # the note below says whether this machine has one, or what is
        # currently downloading.
        self._cookie_download = ""
        self._cookies_note = ctk.CTkLabel(
            card, text="", font=FONT_TINY, text_color=MUTED, anchor="w",
            justify="left", wraplength=560,
        )
        self._cookies_note.grid(
            row=rows["index"], column=0, columnspan=2, sticky="w",
            padx=18, pady=(0, 12),
        )
        rows["index"] += 1

        self._archive_var = tk.BooleanVar(value=False)
        self._toggle_row(
            card, rows, "Download archive",
            "Remembers completed video IDs and silently skips them when pasted again",
            self._archive_var,
        )

        self._auto_retry_var = tk.BooleanVar(value=False)
        self._toggle_row(
            card, rows, "Auto-retry failed items on launch",
            "Failed items from the last session go back to the queue at startup",
            self._auto_retry_var,
        )

        self._notify_var = tk.BooleanVar(value=True)
        self._toggle_row(
            card, rows, "Desktop notification when queue finishes",
            "", self._notify_var,
        )
        self._sound_var = tk.BooleanVar(value=True)
        self._toggle_row(
            card, rows, "Finish chime",
            "Soft two-note tone when the whole queue finishes", self._sound_var,
        )

    def _cookies_menu_labels(self) -> None:
        # Replace raw values with human labels; map back on save.
        self._cookie_label_to_value = {COOKIE_LABELS[v]: v for v in COOKIE_BROWSERS}
        self._cookie_value_to_label = {v: COOKIE_LABELS[v] for v in COOKIE_BROWSERS}

    def _build_appearance(self, section) -> None:
        card, rows = self._card(section, "Appearance")
        self._remember_window_var = tk.BooleanVar(value=True)
        self._toggle_row(
            card, rows, "Remember window size & position",
            "Restores the last window geometry, clamped to your screen",
            self._remember_window_var,
        )
        ctk.CTkLabel(
            card,
            text="Tip: collapse or expand the sidebar with the chevron at its bottom.",
            font=FONT_SMALL, text_color=MUTED, anchor="w",
        ).grid(row=rows["index"], column=0, columnspan=2, sticky="w", padx=18, pady=(4, 16))
        rows["index"] += 1

    def _build_advanced(self, section) -> None:
        card, rows = self._card(section, "Advanced")
        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=rows["index"], column=0, columnspan=2, sticky="ew",
                     padx=18, pady=(8, 16))
        ghost_button(actions, "Open logs folder", self._open_logs,
                     width=150, height=32).pack(side="left", padx=(0, 8))
        ghost_button(actions, "Clear download archive", self._clear_archive,
                     width=180, height=32).pack(side="left", padx=(0, 8))
        ghost_button(actions, "Reset all settings", self._reset,
                     width=150, height=32, danger=True).pack(side="left")

    # ------------------------------------------------------------------
    # refresh / save
    # ------------------------------------------------------------------
    def refresh(self) -> None:
        settings = self.app.settings
        self._folder_var.set(settings.download_folder)
        self._subfolders_var.set(bool(settings.get("download_subfolders", True)))
        self._parallel_var.set(str(settings.parallel_downloads))
        self._parallel_segment.set(str(settings.parallel_downloads))
        low, high = settings.validated_delays()
        self._delay_min_var.set(str(settings.delay_min if settings.delay_min >= 2 else low))
        self._delay_max_var.set(
            str(settings.delay_max if settings.delay_max >= settings.delay_min else high)
        )
        self._auto_update_var.set(bool(settings.get("auto_update_ytdlp", True)))
        self._keep_awake_var.set(bool(settings.get("keep_awake", True)))
        self._subtitles_var.set(bool(settings.get("subtitles_enabled", False)))
        self._subtitle_langs_var.set(settings.subtitle_langs or "en")
        self._cookies_var.set(self._cookie_value_to_label.get(settings.cookies_browser,
                                                              COOKIE_LABELS["None"]))
        self.update_cookie_note()
        self._archive_var.set(bool(settings.get("archive_enabled", False)))
        self._auto_retry_var.set(bool(settings.get("auto_retry_on_launch", False)))
        self._notify_var.set(bool(settings.get("finish_notification", True)))
        self._sound_var.set(bool(settings.get("finish_sound", True)))
        self._remember_window_var.set(bool(settings.get("remember_window", True)))
        self._queue_mode_var.set(
            next((label for label, mode in self._queue_mode_labels.items()
                  if mode == settings.queue_mode),
                 self._queue_mode_values[0])
        )
        self._refresh_versions()
        self._highlight_nav(None)

    def _cookie_value(self) -> str:
        label = self._cookies_var.get()
        if label.startswith("Off"):
            return "None"
        return self._cookie_label_to_value.get(label, "None")

    def set_cookie_download(self, text: str) -> None:
        """Show live download progress ("" clears it and re-reads the state)."""
        self._cookie_download = text
        self.update_cookie_note()

    def update_cookie_note(self) -> None:
        """Say whether a JavaScript runtime is available for cookie downloads.

        Public because a background deno download finishes while this view may
        be sitting on screen: the app re-runs it so the note cannot keep saying
        "no runtime found" after the runtime has just been installed.
        """
        if self._cookie_download:
            self._cookies_note.configure(
                text=self._cookie_download, text_color=ACCENT
            )
            return
        if self._cookie_value() == "None":
            self._cookies_note.configure(
                text="Cookie sessions need the deno JavaScript runtime; MeTube "
                     "fetches it automatically when cookies are on.",
                text_color=MUTED,
            )
            return
        path = binaries.js_runtime_path()
        if path is not None:
            self._cookies_note.configure(
                text=f"JavaScript runtime found: {path}", text_color=MUTED
            )
            return
        self._cookies_note.configure(
            text="No JavaScript runtime found: YouTube returns no formats for cookie "
                 "sessions without deno. Press \u201cRe-download engine\u201d to "
                 "fetch it, or untick cookies.",
            text_color=theme.WARNING,
        )

    def _refresh_versions(self) -> None:
        info = binaries.version_info()
        lines = []
        for name, version in info.items():
            lines.append(f"{name}: {version}")
        cookie_runtime = binaries.js_runtime_version()
        if cookie_runtime:
            lines.append(f"deno (cookie support): {cookie_runtime}")
        last = self.app.settings.get("last_ytdlp_check", "")
        if last:
            lines.append(f"last update check: {last}")
        self._versions_label.configure(text="\n".join(lines))

    def _highlight_nav(self, key: str | None) -> None:
        for name, button in self._nav_buttons.items():
            if name == key:
                button.configure(text_color=ACCENT, fg_color="#2A2113")
            else:
                button.configure(text_color=MUTED, fg_color="transparent")

    def _scroll_to(self, key: str) -> None:
        self._highlight_nav(key)
        keys = [k for k, _ in SECTIONS]
        index = keys.index(key)
        total = len(keys)
        try:
            self._body._parent_canvas.yview_moveto(max(0.0, index / total))
        except Exception:  # noqa: BLE001
            log.debug("scroll failed", exc_info=True)

    # ------------------------------------------------------------------
    def _browse_folder(self) -> None:
        current = self._folder_var.get() or str(self.app.settings.download_folder)
        chosen = filedialog.askdirectory(
            parent=self, title="Choose download folder", initialdir=current
        )
        if chosen:
            self._folder_var.set(chosen)

    def _check_update(self) -> None:
        self.app.check_updates_now()

    def _redownload(self) -> None:
        self.app.redownload_components()

    def _open_logs(self) -> None:
        self.app.open_logs_folder()

    def _clear_archive(self) -> None:
        if messagebox.askyesno(
            "MeTube", "Clear the download archive?\n\nPreviously downloaded videos "
            "can be downloaded again."
        ):
            from .. import store

            store.clear_archive()
            self.app.show_toast("Download archive cleared")

    def _reset(self) -> None:
        self.app.reset_settings()

    def _save(self) -> None:
        folder = (self._folder_var.get() or "").strip()
        if not folder:
            messagebox.showwarning("MeTube", "Please choose a download folder.")
            return
        try:
            low = int(self._delay_min_var.get().strip())
            high = int(self._delay_max_var.get().strip())
        except ValueError:
            messagebox.showwarning("MeTube", "Delays must be whole numbers.")
            return
        if low < 2:
            messagebox.showwarning("MeTube", "Minimum delay must be at least 2 seconds.")
            return
        if high < low:
            messagebox.showwarning("MeTube", "Maximum delay must be >= minimum delay.")
            return

        cookies_label = self._cookies_var.get()
        cookies_value = self._cookie_label_to_value.get(cookies_label, "None")
        if cookies_label.startswith("Off"):
            cookies_value = "None"

        values = {
            "download_folder": folder,
            "download_subfolders": bool(self._subfolders_var.get()),
            "parallel_downloads": max(1, min(4, int(self._parallel_var.get() or 1))),
            "delay_min": low,
            "delay_max": high,
            "queue_mode": self._queue_mode_labels.get(
                self._queue_mode_var.get(), "manual"
            ),
            "auto_update_ytdlp": bool(self._auto_update_var.get()),
            "keep_awake": bool(self._keep_awake_var.get()),
            "subtitles_enabled": bool(self._subtitles_var.get()),
            "subtitle_langs": self._subtitle_langs_var.get(),
            "cookies_browser": cookies_value,
            "archive_enabled": bool(self._archive_var.get()),
            "auto_retry_on_launch": bool(self._auto_retry_var.get()),
            "finish_notification": bool(self._notify_var.get()),
            "finish_sound": bool(self._sound_var.get()),
            "remember_window": bool(self._remember_window_var.get()),
        }
        accepted = self.app.apply_settings(values)
        if accepted:
            self.app.show_toast("Settings saved")
        else:
            actual = self.app.settings.download_folder
            self._folder_var.set(actual)
            messagebox.showwarning(
                "MeTube",
                f"This folder can't be used:\n{folder}\n\n"
                f"Downloads will be saved to:\n{actual}",
            )
            self.app.show_toast("Download folder changed to a usable folder")
        self._refresh_versions()
        self.app.show_view("queue")
