"""Modal dialogs (first run / restore session), Ember styled.

The deferred-grab pattern from 1.0 is kept: ``grab_set`` only after the
window is mapped, wrapped in try/except TclError.
"""

from __future__ import annotations

import logging
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from .. import theme
from .. import config
from ..theme import (
    ACCENT,
    BORDER,
    CARD,
    FONT_BODY,
    FONT_BUTTON,
    FONT_HEADING,
    FONT_SMALL,
    INPUT,
    MUTED,
    TEXT,
)

log = logging.getLogger("metube.ui.dialogs")


class BaseDialog(ctk.CTkToplevel):
    def __init__(self, master, title: str = "MeTube", width: int = 520, height: int = 220):
        super().__init__(master)
        self.title(title)
        self.configure(fg_color=theme.BG)
        self.resizable(False, False)
        self.result = None
        self._closed = False
        try:
            self.transient(master)
        except Exception:  # noqa: BLE001
            pass
        self.geometry(f"{width}x{height}")
        self.protocol("WM_DELETE_WINDOW", self._on_close_request)
        self.after(60, self._center)
        self.after(150, self._safe_grab)
        self.after(600, self._ensure_mapped)

    def _ensure_mapped(self) -> None:
        """Safety net for window managers that refuse to map (or leave
        unfocused) a transient whose master was not yet visible when the
        dialog was created — GNOME/Mutter via XWayland has been seen to
        strand the first-run dialog that way. If the window is still
        unmapped 600 ms after creation, force it on screen."""
        try:
            if not self.winfo_exists() or self.winfo_ismapped():
                return
            log.warning("dialog did not map on its own — forcing it visible")
            self.deiconify()
            self.lift()
            try:
                self.attributes("-topmost", True)
            except tk.TclError:
                pass
            self.after(400, self._drop_topmost)
            self._safe_grab()
        except Exception:  # noqa: BLE001 - best effort, never block startup
            log.debug("mapping watchdog failed", exc_info=True)

    def _drop_topmost(self) -> None:
        try:
            self.attributes("-topmost", False)
        except tk.TclError:
            pass

    def _center(self) -> None:
        try:
            self.update_idletasks()
            master = self.master
            if master is not None and master.winfo_viewable():
                x = master.winfo_rootx() + (master.winfo_width() - self.winfo_width()) // 2
                y = master.winfo_rooty() + (master.winfo_height() - self.winfo_height()) // 3
            else:
                x = (self.winfo_screenwidth() - self.winfo_width()) // 2
                y = (self.winfo_screenheight() - self.winfo_height()) // 3
            self.geometry(f"+{max(0, x)}+{max(0, y)}")
        except Exception:  # noqa: BLE001
            pass

    def _safe_grab(self) -> None:
        try:
            self.lift()
            self.focus_force()
            self.grab_set()
        except tk.TclError:
            log.debug("grab_set deferred (window not mapped yet)")

    def _release_grab(self) -> None:
        try:
            self.grab_release()
        except tk.TclError:
            pass

    def _on_close_request(self) -> None:
        self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._release_grab()
        try:
            self.destroy()
        except tk.TclError:
            pass


class FirstRunDialog(BaseDialog):
    """'Choose where your downloads will be saved'."""

    def __init__(self, master, default_folder: Path):
        super().__init__(master, "MeTube — first run", 560, 240)
        self._folder = str(default_folder)

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=24, pady=20)

        ctk.CTkLabel(
            body, text="Welcome to MeTube", font=FONT_HEADING, text_color=TEXT, anchor="w"
        ).pack(fill="x")
        ctk.CTkLabel(
            body,
            text="Choose where your downloads will be saved",
            font=FONT_BODY, text_color=MUTED, anchor="w",
        ).pack(fill="x", pady=(4, 14))

        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x")
        row.grid_columnconfigure(0, weight=1)
        self._entry = ctk.CTkEntry(
            row, font=FONT_BODY, fg_color=INPUT, border_color=BORDER, text_color=TEXT,
        )
        self._entry.insert(0, self._folder)
        self._entry.grid(row=0, column=0, sticky="ew")
        ctk.CTkButton(
            row, text="Browse…", width=92, height=30, font=FONT_BUTTON,
            fg_color="transparent", border_width=1, border_color=BORDER,
            hover_color=CARD, text_color=TEXT, command=self._browse,
        ).grid(row=0, column=1, padx=(8, 0))

        buttons = ctk.CTkFrame(body, fg_color="transparent")
        buttons.pack(fill="x", pady=(22, 0))
        ctk.CTkButton(
            buttons, text="Save and continue", width=170, height=34, font=FONT_BUTTON,
            fg_color=ACCENT, hover_color="#D97706", text_color="#1A1206",
            command=self._confirm,
        ).pack(side="right")
        ctk.CTkButton(
            buttons, text="Use default", width=120, height=34, font=FONT_BUTTON,
            fg_color="transparent", border_width=1, border_color=BORDER,
            hover_color=CARD, text_color=TEXT, command=self._use_default,
        ).pack(side="right", padx=(0, 8))

    def _browse(self) -> None:
        chosen = filedialog.askdirectory(
            parent=self, title="Choose download folder", initialdir=self._folder
        )
        if chosen:
            self._folder = chosen
            self._entry.delete(0, "end")
            self._entry.insert(0, chosen)

    def _use_default(self) -> None:
        self.result = str(config.default_download_folder())
        self.close()

    def _confirm(self) -> None:
        value = (self._entry.get() or "").strip()
        self.result = value or str(config.default_download_folder())
        self.close()


class RestoreSessionDialog(BaseDialog):
    def __init__(self, master, pending: int, retried: int = 0):
        super().__init__(master, "MeTube — restore session", 540, 230)

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=24, pady=20)

        ctk.CTkLabel(
            body, text="Restore previous session?", font=FONT_HEADING,
            text_color=TEXT, anchor="w",
        ).pack(fill="x")
        message = (
            f"Restore {pending} unfinished item{'s' if pending != 1 else ''} from "
            "your previous session?\nThey will wait in the queue until you press Start."
        )
        if retried:
            message += (
                f"\n{retried} failed item{'s' if retried != 1 else ''} "
                "will be re-queued automatically."
            )
        ctk.CTkLabel(
            body, text=message, font=FONT_BODY, text_color=MUTED, anchor="w",
            justify="left",
        ).pack(fill="x", pady=(6, 18))
        ctk.CTkLabel(
            body, text="Choose No to clear the saved queue.",
            font=FONT_SMALL, text_color=MUTED, anchor="w",
        ).pack(fill="x")

        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.pack(fill="x", padx=24, pady=(0, 20))
        ctk.CTkButton(
            buttons, text="Yes, restore", width=140, height=34, font=FONT_BUTTON,
            fg_color=ACCENT, hover_color="#D97706", text_color="#1A1206",
            command=lambda: self._answer(True),
        ).pack(side="right")
        ctk.CTkButton(
            buttons, text="No, clear", width=110, height=34, font=FONT_BUTTON,
            fg_color="transparent", border_width=1, border_color=BORDER,
            hover_color=CARD, text_color=TEXT, command=lambda: self._answer(False),
        ).pack(side="right", padx=(0, 8))

    def _answer(self, value: bool) -> None:
        self.result = value
        self.close()
