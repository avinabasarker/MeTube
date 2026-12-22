"""A single queue card (Ember design).

Layout: 3px status edge strip on the far left that shifts colour with the
status, a drag grip for queued items, thumbnail, title + format badge, meta
line, coloured status line, thin progress bar, and compact icon actions with
tooltips on the right.  Double-click opens a completed file; right-click
opens a context menu with every available action.
"""

from __future__ import annotations

import logging
import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageDraw

from .. import theme
from ..models import STATUS_CANCELLED, STATUS_COMPLETED, STATUS_PAUSED, QueueItem
from ..theme import (
    ACCENT,
    BORDER,
    BORDER_STRONG,
    CARD,
    CARD_HOVER,
    FONT_BADGE,
    FONT_HEADING,
    FONT_SMALL,
    INPUT,
    MUTED,
    status_color,
    status_edge_color,
)
from .widgets import Tooltip

log = logging.getLogger("metube.ui.card")

THUMB = (120, 68)


def _thumb_placeholder() -> ctk.CTkImage:
    base = Image.new("RGB", THUMB, (23, 22, 25))
    draw = ImageDraw.Draw(base)
    draw.rounded_rectangle((0, 0, THUMB[0] - 1, THUMB[1] - 1), radius=8, fill=(35, 32, 39))
    cx, cy = THUMB[0] / 2, THUMB[1] / 2
    draw.polygon(
        [(cx - 9, cy - 13), (cx - 9, cy + 13), (cx + 14, cy)], fill=(74, 70, 63)
    )
    return ctk.CTkImage(light_image=base, size=THUMB)


class QueueCard(ctk.CTkFrame):
    def __init__(self, master, item: QueueItem, controller, main_view) -> None:
        super().__init__(
            master, fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDER
        )
        self.item = item
        self.controller = controller
        self.main_view = main_view
        self._button_key: tuple = ()
        self._buttons: list[ctk.CTkButton] = []
        self._menus: list[tk.Menu] = []
        self._thumb_image = None
        self._placeholder = _thumb_placeholder()

        self.grid_columnconfigure(3, weight=1)
        self._build()
        self.refresh()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        # Status edge strip (single row: the card is one grid row tall).
        # height=10 keeps CTkFrame's default 200px requested height from
        # inflating the grid row; sticky="nsw" stretches it to the real height.
        self._edge = ctk.CTkFrame(self, fg_color=ACCENT, width=3, height=10,
                                  corner_radius=2)
        self._edge.grid(row=0, column=0, sticky="nsw", padx=(2, 0), pady=8)

        # Drag grip (visible for queued items only)
        self._grip = ctk.CTkLabel(
            self, text="", width=18, height=44, cursor="fleur", fg_color="transparent"
        )
        self._grip.grid(row=0, column=1, padx=(4, 0), sticky="ns")
        self._grip.bind("<ButtonPress-1>", self._on_grip_press)
        self._grip.bind("<B1-Motion>", self._on_grip_motion)
        self._grip.bind("<ButtonRelease-1>", self._on_grip_release)

        # Thumbnail
        self._thumb = ctk.CTkLabel(
            self, image=self._placeholder, text="", width=THUMB[0], height=THUMB[1]
        )
        self._thumb.grid(row=0, column=2, padx=(10, 12), pady=10, sticky="n")

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.grid(row=0, column=3, sticky="ew", padx=(0, 4), pady=(10, 10))
        content.grid_columnconfigure(0, weight=1)

        self._title = ctk.CTkLabel(
            content, text="", font=FONT_HEADING, text_color=theme.TEXT,
            anchor="w", justify="left", wraplength=430,
        )
        self._title.grid(row=0, column=0, sticky="ew")
        self._badge = ctk.CTkLabel(
            content, text="", font=FONT_BADGE, text_color=MUTED,
            fg_color=INPUT, corner_radius=6, width=44, height=20,
        )
        self._badge.grid(row=0, column=1, sticky="e", padx=(8, 0))

        self._meta = ctk.CTkLabel(content, text="", font=FONT_SMALL, text_color=MUTED, anchor="w")
        self._meta.grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 0))

        self._status = ctk.CTkLabel(content, text="", font=FONT_SMALL, text_color=theme.TEXT, anchor="w")
        self._status.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))

        self._progress = ctk.CTkProgressBar(
            content, height=5, corner_radius=3, progress_color=ACCENT,
            fg_color="#26241B",
        )
        self._progress.set(0)
        self._progress.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 0))

        # Actions column
        self._actions = ctk.CTkFrame(self, fg_color="transparent")
        self._actions.grid(row=0, column=4, padx=(4, 10), pady=10, sticky="ns")

        for widget in (self, self._title, self._meta, self._status):
            widget.bind("<Double-Button-1>", self._on_double_click, add="+")
            widget.bind("<Button-3>", self._on_context, add="+")
        self._thumb.bind("<Double-Button-1>", self._on_double_click, add="+")
        self._thumb.bind("<Button-3>", self._on_context, add="+")

    # ------------------------------------------------------------------
    def set_thumbnail(self, ctk_image) -> None:
        self._thumb_image = ctk_image
        self._thumb.configure(image=ctk_image, text="")

    def refresh(self) -> None:
        item = self.item
        self._title.configure(text=item.display_title)
        self._meta.configure(text=item.meta_line)
        self._badge.configure(text=item.fmt)
        status = item.status
        self._status.configure(text=status, text_color=status_color(status))
        self._edge.configure(fg_color=status_edge_color(status))
        if status.startswith("Completed"):
            self._progress.configure(progress_color=theme.SUCCESS)
            self._progress.set(1.0)
        elif status.startswith("Failed"):
            self._progress.configure(progress_color=theme.FAILURE)
            self._progress.set(max(0.0, min(1.0, item.progress / 100.0)))
        elif status == STATUS_CANCELLED:
            self._progress.configure(progress_color=BORDER_STRONG)
            self._progress.set(0.0)
        else:
            self._progress.configure(progress_color=ACCENT)
            self._progress.set(max(0.0, min(1.0, item.progress / 100.0)))
        self._render_grip()
        self._render_buttons()

    def _render_grip(self) -> None:
        if self.item.status == "Queued":
            grip = theme.tinted_icon("drag", 18, BORDER_STRONG)
            self._grip.configure(image=grip, text="")
            self._grip.configure(cursor="fleur")
        else:
            self._grip.configure(image=None, text="")
            self._grip.configure(cursor="arrow")

    # ------------------------------------------------------------------
    # actions
    # ------------------------------------------------------------------
    def _specs(self) -> list[tuple[str, str, str, callable]]:
        """(icon, tooltip, kind, command) per current status."""
        item = self.item
        controller = self.controller
        status = item.status
        if status == STATUS_PAUSED:
            return [
                ("play", "Resume queue", "accent", controller.on_resume),
                ("dismiss", "Cancel", "danger", lambda: controller.on_cancel(item.id)),
            ]
        if status.startswith("Failed"):
            return [
                ("retry", "Retry", "accent", lambda: controller.on_retry(item.id)),
                ("dismiss", "Remove", "danger", lambda: controller.on_dismiss(item.id)),
            ]
        if status.startswith("Completed"):
            return [
                ("folder", "Show in folder", "accent", lambda: controller.on_show_in_folder(item)),
                ("open", "Open file", "accent", lambda: controller.on_open_file(item)),
            ]
        if status == STATUS_CANCELLED:
            return [
                ("retry", "Retry", "accent", lambda: controller.on_retry(item.id)),
                ("dismiss", "Remove", "danger", lambda: controller.on_dismiss(item.id)),
            ]
        if status == "Queued":
            return [
                ("play", "Start queue", "accent", controller.on_start_queue),
                ("dismiss", "Remove", "danger", lambda: controller.on_dismiss(item.id)),
            ]
        # Starting / Downloading / Converting / Retrying / Cooling
        return [
            ("pause", "Pause queue", "accent", controller.on_pause),
            ("dismiss", "Cancel", "danger", lambda: controller.on_cancel(item.id)),
        ]

    def _render_buttons(self) -> None:
        specs = self._specs()
        key = tuple(icon for icon, _, _, _ in specs)
        if key == self._button_key:
            return
        self._button_key = key
        for button in self._buttons:
            button.destroy()
        self._buttons = []
        for icon, tooltip, kind, command in specs:
            color = theme.FAILURE if kind == "danger" else MUTED
            hover = "#3A2420" if kind == "danger" else CARD_HOVER
            button = ctk.CTkButton(
                self._actions,
                image=theme.tinted_icon(icon, 20, color),
                text="",
                width=30,
                height=30,
                corner_radius=8,
                fg_color="transparent",
                hover_color=hover,
                command=command,
            )
            button.pack(pady=2)
            Tooltip(button, tooltip)
            self._buttons.append(button)

    # ------------------------------------------------------------------
    # interactions
    # ------------------------------------------------------------------
    def _on_double_click(self, _event=None) -> None:
        if self.item.status.startswith("Completed"):
            self.controller.on_open_file(self.item)

    def _menu(self) -> tk.Menu:
        menu = tk.Menu(
            self, tearoff=0, background="#26241B", foreground=theme.TEXT,
            activebackground="#33281A", activeforeground=theme.TEXT,
            borderwidth=1, relief="solid", font=(theme.FONT_FAMILY, 10),
        )
        item = self.item
        status = item.status
        controller = self.controller
        if status == STATUS_PAUSED:
            menu.add_command(label="Resume queue", command=controller.on_resume)
            menu.add_command(label="Cancel", command=lambda: controller.on_cancel(item.id))
        elif status.startswith("Failed"):
            menu.add_command(label="Retry", command=lambda: controller.on_retry(item.id))
            menu.add_command(label="Remove", command=lambda: controller.on_dismiss(item.id))
        elif status.startswith("Completed"):
            menu.add_command(label="Show in folder", command=lambda: controller.on_show_in_folder(item))
            menu.add_command(label="Open file", command=lambda: controller.on_open_file(item))
            menu.add_separator()
            menu.add_command(label="Remove from queue", command=lambda: controller.on_dismiss(item.id))
        elif status == STATUS_CANCELLED:
            menu.add_command(label="Retry", command=lambda: controller.on_retry(item.id))
            menu.add_command(label="Remove", command=lambda: controller.on_dismiss(item.id))
        elif status == "Queued":
            menu.add_command(label="Start queue", command=controller.on_start_queue)
            menu.add_command(label="Remove", command=lambda: controller.on_dismiss(item.id))
        else:
            menu.add_command(label="Pause queue", command=controller.on_pause)
            menu.add_command(label="Cancel", command=lambda: controller.on_cancel(item.id))
        return menu

    def _on_context(self, event) -> None:
        menu = self._menu()
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    # ------------------------------------------------------------------
    # drag reorder (delegated to the main view)
    # ------------------------------------------------------------------
    def _on_grip_press(self, event) -> None:
        if self.item.status == "Queued":
            self.main_view.begin_drag(self, event)

    def _on_grip_motion(self, event) -> None:
        if self.item.status == "Queued":
            self.main_view.drag_motion(event)

    def _on_grip_release(self, event) -> None:
        if self.item.status == "Queued":
            self.main_view.end_drag(event)
