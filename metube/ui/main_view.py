"""Main queue view: stats header, quick-pick chips, cards, toolbar, input."""

from __future__ import annotations

import logging
import tkinter as tk

import customtkinter as ctk

from .. import theme
from ..models import ALL_FORMATS, QUALITIES
from ..theme import (
    ACCENT,
    BORDER,
    CARD,
    FONT_BODY,
    FONT_HEADING,
    FONT_SMALL,
    FONT_TITLE,
    INPUT,
    MUTED,
    TEXT,
)
from ..utils import humanize_speed
from .card import QueueCard
from .widgets import (
    EmptyState,
    GradientButton,
    PlaceholderTextbox,
    Chip,
    ghost_button,
)

log = logging.getLogger("metube.ui.main")

PLACEHOLDER = "Paste YouTube links — separate with commas or new lines"

# Quick-pick presets: (chip label, format, quality or None)
PRESETS = (
    ("MP3 Music", "MP3", None),
    ("1080p MP4", "MP4", "1080p"),
    ("Best MP4", "MP4", "Best Available"),
)


class MainView(ctk.CTkFrame):
    def __init__(self, master, app) -> None:
        super().__init__(master, fg_color=theme.BG)
        self.app = app
        self._dragging = None
        self._drag_index = -1
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self._build()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        # --- stats header -------------------------------------------------
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 4))
        header.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            header, text="Queue", font=FONT_TITLE, text_color=TEXT, anchor="w"
        ).grid(row=0, column=0, sticky="w")

        stats_block = ctk.CTkFrame(header, fg_color="transparent")
        stats_block.grid(row=0, column=1, sticky="e")
        self._stats_label = ctk.CTkLabel(
            stats_block, text="", font=FONT_SMALL, text_color=MUTED, anchor="e"
        )
        self._stats_label.grid(row=0, column=0, sticky="e")
        self._overall_bar = ctk.CTkProgressBar(
            stats_block, height=4, width=180, corner_radius=2,
            progress_color=ACCENT, fg_color="#26241B",
        )
        self._overall_bar.set(0)
        self._overall_bar.grid(row=0, column=1, sticky="e", padx=(16, 0))

        # --- chips ---------------------------------------------------------
        chips = ctk.CTkFrame(self, fg_color="transparent")
        chips.grid(row=1, column=0, sticky="ew", padx=24, pady=(6, 2))
        self._chips: list[Chip] = []
        for label, fmt, quality in PRESETS:
            chip = Chip(chips, label, command=lambda f=fmt, q=quality: self._apply_preset(f, q))
            chip.pack(side="left", padx=(0, 8))
            self._chips.append(chip)

        # --- queue area ----------------------------------------------------
        self.queue_frame = ctk.CTkScrollableFrame(self, fg_color=theme.BG)
        self.queue_frame.grid(row=2, column=0, sticky="nsew", padx=16, pady=(4, 4))
        self.queue_frame.grid_columnconfigure(0, weight=1)

        self.empty_state = EmptyState(
            self.queue_frame,
            "Paste a YouTube link to begin",
            "Drag & drop links onto this window · Ctrl+Enter adds · press Start to begin",
        )
        self.empty_state.grid(row=0, column=0, pady=60)

        # --- toolbar ---------------------------------------------------------
        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 4))
        toolbar.grid_columnconfigure(6, weight=1)

        self.queue_count_label = ctk.CTkLabel(
            toolbar, text="0 items", font=FONT_SMALL, text_color=MUTED, anchor="w"
        )
        self.queue_count_label.grid(row=0, column=0, sticky="w")

        self.start_button = GradientButton(
            toolbar, text="Start", command=self.app.on_start_queue,
            width=104, height=32, font=FONT_SMALL,
        )
        self.start_button.grid(row=0, column=1, padx=(14, 6))

        self.pause_button = ghost_button(
            toolbar, "Pause All", command=self.app.on_toggle_pause, width=104, height=32
        )
        self.pause_button.grid(row=0, column=2, padx=(0, 6))

        self.cancel_all_button = ghost_button(
            toolbar, "Cancel All", command=self.app.on_cancel_all,
            width=104, height=32, danger=True,
        )
        self.cancel_all_button.grid(row=0, column=3, padx=(0, 6))

        self.clear_button = ghost_button(
            toolbar, "Clear Completed", command=self.app.on_clear_completed,
            width=130, height=32,
        )
        self.clear_button.grid(row=0, column=4, padx=(0, 6))

        self.folder_label = ctk.CTkLabel(
            toolbar, text="", font=FONT_SMALL, text_color=MUTED, anchor="w",
            cursor="hand2", justify="right",
        )
        self.folder_label.grid(row=0, column=6, sticky="e")
        self.folder_label.bind("<Button-1>", lambda _e: self.app.open_download_folder())

        # --- input row -------------------------------------------------------
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(row=4, column=0, sticky="ew", padx=24, pady=(4, 16))
        bottom.grid_columnconfigure(0, weight=1)

        self.input_box = PlaceholderTextbox(bottom, placeholder=PLACEHOLDER, height=76)
        self.input_box.grid(row=0, column=0, sticky="ew")
        self.input_box.bind("<Control-Return>", self._on_ctrl_return, add="+")

        add_row = ctk.CTkFrame(bottom, fg_color="transparent")
        add_row.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        add_row.grid_columnconfigure(0, weight=1)

        self.engine_hint = ctk.CTkLabel(
            add_row, text="", font=FONT_SMALL, text_color=MUTED, anchor="e"
        )
        self.engine_hint.grid(row=0, column=0, sticky="e", padx=(0, 12))

        self.format_menu = ctk.CTkOptionMenu(
            add_row,
            values=list(ALL_FORMATS),
            width=96,
            height=32,
            font=FONT_SMALL,
            fg_color=INPUT,
            button_color="#26241B",
            button_hover_color="#33281A",
            text_color=TEXT,
            dropdown_fg_color="#26241B",
            dropdown_text_color=TEXT,
            dropdown_hover_color="#33281A",
            command=self._on_format_change,
        )
        self.format_menu.grid(row=0, column=1, padx=(0, 8))

        self.quality_menu = ctk.CTkOptionMenu(
            add_row,
            values=list(QUALITIES),
            width=140,
            height=32,
            font=FONT_SMALL,
            fg_color=INPUT,
            button_color="#26241B",
            button_hover_color="#33281A",
            text_color=TEXT,
            dropdown_fg_color="#26241B",
            dropdown_text_color=TEXT,
            dropdown_hover_color="#33281A",
        )
        self.quality_menu.grid(row=0, column=2, padx=(0, 12))

        self.add_button = GradientButton(
            add_row, text="Add to Queue", command=self.app.add_links,
            width=150, height=38,
        )
        self.add_button.grid(row=0, column=3)

    # ------------------------------------------------------------------
    # presets / dropdowns
    # ------------------------------------------------------------------
    def sync_chips(self) -> None:
        fmt = self.format_menu.get()
        quality = self.quality_menu.get()
        for chip, (label, pfmt, pquality) in zip(self._chips, PRESETS):
            active = fmt == pfmt and (
                pquality is None or quality == pquality
            )
            chip.set_active(active)

    def _apply_preset(self, fmt: str, quality: str | None) -> None:
        self.format_menu.set(fmt)
        if quality is not None:
            self.quality_menu.set(quality)
        self.sync_chips()
        self._sync_quality_state()

    def _on_format_change(self, _value=None) -> None:
        self.sync_chips()
        self._sync_quality_state()

    def _sync_quality_state(self) -> None:
        if self.format_menu.get() == "MP4":
            self.quality_menu.configure(
                state="normal", fg_color=INPUT, button_color="#26241B", text_color=TEXT
            )
        else:
            self.quality_menu.configure(
                state="disabled", fg_color="#1B1A1F", button_color="#1B1A1F",
                text_color=MUTED,
            )

    def sync_dropdowns(self) -> None:
        settings = self.app.settings
        self.format_menu.set(settings.default_format)
        self.quality_menu.set(settings.default_quality)
        self._sync_quality_state()
        self.sync_chips()

    def get_format(self) -> str:
        return self.format_menu.get()

    def get_quality(self) -> str:
        return self.quality_menu.get()

    # ------------------------------------------------------------------
    def _on_ctrl_return(self, _event=None):
        self.app.add_links()
        return "break"

    # ------------------------------------------------------------------
    # cards + drag reorder
    # ------------------------------------------------------------------
    def ensure_card(self, item, cards: dict) -> QueueCard:
        card = cards.get(item.id)
        if card is not None:
            return card
        card = QueueCard(self.queue_frame, item, self.app, self)
        cards[item.id] = card
        self._regrid(cards)
        return card

    def remove_card(self, item_id: str, cards: dict) -> None:
        card = cards.pop(item_id, None)
        if card is not None:
            card.destroy()
        self._regrid(cards)

    def regrid(self, cards: dict, order: list[str] | None = None) -> None:
        self._regrid(cards, order)

    def _regrid(self, cards: dict, order: list[str] | None = None) -> None:
        if order is not None:
            sequence = [cards[i] for i in order if i in cards]
            sequence += [c for c in cards.values() if c not in sequence]
        else:
            sequence = list(cards.values())
        for index, card in enumerate(sequence):
            card.grid(row=index, column=0, sticky="ew", pady=4, padx=4)

    def set_empty_state(self, visible: bool) -> None:
        if visible:
            self.empty_state.grid(row=0, column=0, pady=60)
        else:
            self.empty_state.grid_remove()

    # ------------------------------------------------------------------
    # drag reorder plumbing
    # ------------------------------------------------------------------
    def begin_drag(self, card: QueueCard, event) -> None:
        self._dragging = card
        cards = self.app.cards
        order = self._current_order(cards)
        self._drag_index = order.index(card.item.id)
        try:
            card.configure(fg_color="#2A2113")
        except Exception:  # noqa: BLE001
            pass

    def drag_motion(self, event) -> None:
        card = self._dragging
        if card is None:
            return
        cards = self.app.cards
        order = self._current_order(cards)
        pointer_y = card.winfo_pointery()
        target = self._drag_index
        for index, item_id in enumerate(order):
            other = cards.get(item_id)
            if other is None or other is card:
                continue
            top = other.winfo_rooty()
            bottom = top + other.winfo_height()
            if top <= pointer_y <= bottom:
                target = index
                break
        if target != self._drag_index:
            order.pop(self._drag_index)
            order.insert(target, card.item.id)
            self._drag_index = target
            self._regrid(cards, order)

    def end_drag(self, _event) -> None:
        card = self._dragging
        if card is None:
            return
        self._dragging = None
        try:
            card.configure(fg_color=CARD)
        except Exception:  # noqa: BLE001
            pass
        cards = self.app.cards
        order = self._current_order(cards)
        self._regrid(cards, order)
        self.app.commit_reorder(order)

    def _current_order(self, cards: dict) -> list[str]:
        sequence = sorted(cards.values(), key=lambda c: c.grid_info().get("row", 0))
        return [c.item.id for c in sequence]

    # ------------------------------------------------------------------
    # stats / toolbar sync
    # ------------------------------------------------------------------
    def update_stats(self, counts: dict, aggregate_speed: float) -> None:
        total = counts.get("total", 0)
        completed = counts.get("completed", 0)
        active = counts.get("active", 0)
        pending = counts.get("pending", 0)
        running = bool(counts.get("running"))
        self.queue_count_label.configure(
            text=f"{total} item{'s' if total != 1 else ''}"
        )
        self._overall_bar.set((completed / total) if total else 0.0)
        bits = []
        if active:
            bits.append(f"{active} active")
        if pending:
            bits.append(f"{pending} waiting")
        speed = humanize_speed(aggregate_speed)
        if speed and active:
            bits.append(speed)
        if not bits:
            bits.append("idle" if total == 0 else "all done")
        self._stats_label.configure(text="  ·  ".join(bits))

        # Start button only meaningful in manual mode with something to run.
        manual = self.app.settings.queue_mode == "manual"
        can_start = manual and not running and (pending > 0 or active > 0)
        self.start_button.configure(state="normal" if can_start else "disabled")
        if can_start:
            self.start_button.set_text(f"Start ({pending})" if pending else "Start")
        else:
            self.start_button.set_text("Start")
        paused = self.app.queue_manager.is_paused()
        self.pause_button.configure(
            text="Resume All" if paused else "Pause All",
            state="normal" if (active or pending) else "disabled",
        )
