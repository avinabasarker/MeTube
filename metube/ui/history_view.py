"""History panel (Ember design): thumbnail, title, status edge, reveal."""

from __future__ import annotations

import logging
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk

from .. import theme
from .. import store
from ..theme import (
    ACCENT,
    BORDER,
    CARD,
    FONT_BODY,
    FONT_SMALL,
    FONT_TINY,
    MUTED,
    SUCCESS,
    FAILURE,
    TEXT,
)
from ..utils import open_in_explorer
from .widgets import EmptyState, ghost_button

log = logging.getLogger("metube.ui.history")


class HistoryView(ctk.CTkFrame):
    def __init__(self, master, app) -> None:
        super().__init__(master, fg_color=theme.BG)
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._thumbs: dict[str, object] = {}
        self._build()

    def _build(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 8))
        ctk.CTkLabel(
            header, text="History", font=(theme.FONT_FAMILY, 20, "bold"), text_color=TEXT
        ).pack(side="left")
        ctk.CTkLabel(
            header, text="last 100 downloads", font=FONT_SMALL, text_color=MUTED
        ).pack(side="left", padx=(12, 0), pady=(6, 0))
        ghost_button(
            header, "Clear History", self._clear, width=130, height=32, danger=True
        ).pack(side="right")

        self._list = ctk.CTkScrollableFrame(self, fg_color=theme.BG)
        self._list.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 16))
        self._list.grid_columnconfigure(0, weight=1)

    # ------------------------------------------------------------------
    def refresh(self) -> None:
        for child in self._list.winfo_children():
            child.destroy()
        rows = list(reversed(store.load_history()))
        if not rows:
            empty = EmptyState(
                self._list, "No downloads yet",
                "Completed and failed downloads appear here",
                icon="clock",
            )
            empty.grid(row=0, column=0, pady=60)
            return
        for index, row in enumerate(rows):
            self._make_row(index, row)

    def _make_row(self, index: int, row: dict) -> None:
        card = ctk.CTkFrame(
            self._list, fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDER
        )
        card.grid(row=index, column=0, sticky="ew", pady=4, padx=4)
        card.grid_columnconfigure(2, weight=1)

        status = row.get("status", "")
        edge_color = (
            SUCCESS if status.startswith("Completed")
            else FAILURE if status.startswith("Failed")
            else BORDER
        )
        edge = ctk.CTkFrame(card, fg_color=edge_color, width=3, height=10,
                            corner_radius=2)
        edge.grid(row=0, column=0, rowspan=2, sticky="nsw", padx=(2, 0), pady=10)

        thumb_path = row.get("thumbnail") or ""
        thumb_widget = ctk.CTkLabel(card, text="", width=72, height=41)
        thumb_widget.grid(row=0, column=1, rowspan=2, padx=(10, 10), pady=8, sticky="n")
        if thumb_path and Path(thumb_path).is_file():
            image = self._load_thumb(thumb_path)
            if image is not None:
                thumb_widget.configure(image=image, text="")

        timestamp = row.get("timestamp", "")
        ctk.CTkLabel(
            card, text=timestamp, font=FONT_TINY, text_color=MUTED, anchor="w"
        ).grid(row=0, column=2, sticky="w", pady=(8, 0))

        title = row.get("title") or row.get("url") or "(untitled)"
        ctk.CTkLabel(
            card, text=title, font=FONT_BODY, text_color=TEXT, anchor="w",
            justify="left", wraplength=440,
        ).grid(row=0, column=3, sticky="w", padx=(10, 0), pady=(8, 0))

        colour = (
            SUCCESS if status.startswith("Completed")
            else FAILURE if status.startswith("Failed")
            else MUTED
        )
        detail = (
            f"{row.get('fmt', '')}"
            f"{(' · ' + row.get('quality')) if row.get('fmt') == 'MP4' else ''}"
            f" — {status}"
        )
        if row.get("failure_reason") and not status.endswith(row["failure_reason"]):
            detail += f" ({row['failure_reason']})"
        ctk.CTkLabel(card, text=detail, font=FONT_SMALL, text_color=colour, anchor="w").grid(
            row=1, column=2, columnspan=2, sticky="w", pady=(0, 8)
        )

        file_path = row.get("file_path") or ""
        reveal = ghost_button(
            card, "Show in folder", lambda p=file_path: self._reveal(p),
            width=130, height=30,
        )
        reveal.grid(row=0, column=4, rowspan=2, padx=12)

    def _load_thumb(self, path: str):
        cached = self._thumbs.get(path)
        if cached is not None:
            return cached
        try:
            from PIL import Image, ImageOps
            from customtkinter import CTkImage

            with Image.open(path) as raw:
                image = ImageOps.fit(raw.convert("RGB"), (72, 41))
            ctk_image = CTkImage(light_image=image, size=(72, 41))
        except Exception:  # noqa: BLE001
            return None
        self._thumbs[path] = ctk_image
        return ctk_image

    def _reveal(self, file_path: str) -> None:
        if not file_path or not Path(file_path).exists():
            messagebox.showinfo(
                "MeTube", "File location unknown — check your download folder"
            )
            return
        open_in_explorer(file_path)

    def _clear(self) -> None:
        if not messagebox.askyesno("MeTube", "Clear the whole download history?"):
            return
        store.clear_history()
        self.refresh()
