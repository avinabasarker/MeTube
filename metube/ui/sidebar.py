"""Collapsible sidebar navigation (Queue / History / Settings).

Expanded: icon + label rows with the active item drawn as an amber gradient
pill.  Collapsed: a 62px icon rail with tooltips.  The choice is remembered
in settings.  A chevron toggle sits at the bottom next to the version label.
"""

from __future__ import annotations

import customtkinter as ctk
from PIL import Image

from .. import theme
from ..theme import (
    ACCENT,
    ACCENT_HOVER,
    ACCENT_SOFT,
    FONT_BODY,
    FONT_BUTTON,
    FONT_TINY,
    MUTED,
    SIDEBAR,
    SIDEBAR_HOVER,
    TEXT,
)

WIDE = 190
NARROW = 62

ACTIVE_GRAD = None  # rendered lazily per state


class NavItem(ctk.CTkFrame):
    """One navigation row; active state uses a subtle amber gradient."""

    def __init__(self, master, icon: str, label: str, command, collapsed: bool):
        super().__init__(master, fg_color="transparent", corner_radius=10)
        self._icon_name = icon
        self._label = label
        self._command = command
        self._collapsed = collapsed
        self._active = False
        self._hover = False
        self.grid_columnconfigure(1, weight=1)
        self._icon_label = ctk.CTkLabel(self, text="", width=30, height=30)
        self._icon_label.grid(row=0, column=0, padx=(8, 4), pady=6, sticky="w")
        self._text_label = ctk.CTkLabel(self, text=label, font=FONT_BODY, text_color=TEXT)
        self._text_label.grid(row=0, column=1, sticky="w", padx=(2, 8))
        for widget in (self, self._icon_label, self._text_label):
            widget.bind("<Enter>", self._on_enter, add="+")
            widget.bind("<Leave>", self._on_leave, add="+")
            widget.bind("<Button-1>", self._on_click, add="+")
        self._render()

    # ------------------------------------------------------------------
    def _on_enter(self, _e=None) -> None:
        self._hover = True
        self._render()
        try:
            self.configure(cursor="hand2")
        except Exception:  # noqa: BLE001
            pass

    def _on_leave(self, _e=None) -> None:
        self._hover = False
        self._render()

    def _on_click(self, _e=None) -> None:
        self._command()

    def set_collapsed(self, collapsed: bool) -> None:
        self._collapsed = collapsed
        if collapsed:
            self._text_label.grid_remove()
        else:
            self._text_label.grid()
        self._render()

    def set_active(self, active: bool) -> None:
        self._active = active
        self._render()

    def _render(self) -> None:
        color = TEXT if self._active else (TEXT if self._hover else MUTED)
        icon = theme.tinted_icon(self._icon_name, 22, ACCENT if self._active else color)
        self._icon_label.configure(image=icon)
        self._text_label.configure(
            text_color=TEXT, font=FONT_BUTTON if self._active else FONT_BODY
        )
        if self._active:
            self.configure(fg_color="#2A2113")
        elif self._hover:
            self.configure(fg_color=SIDEBAR_HOVER)
        else:
            self.configure(fg_color="transparent")


class Sidebar(ctk.CTkFrame):
    """The left navigation rail."""

    def __init__(self, master, app):
        super().__init__(master, fg_color=SIDEBAR, corner_radius=0, width=WIDE)
        self.app = app
        self._collapsed = bool(app.settings.get("sidebar_collapsed", False))
        self.grid_propagate(False)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(5, weight=1)

        self._build()
        self.apply_collapse(self._collapsed, save=False)

    # ------------------------------------------------------------------
    def _build(self) -> None:
        # Brand row
        self._brand = ctk.CTkFrame(self, fg_color="transparent")
        self._brand.grid(row=0, column=0, sticky="ew", padx=10, pady=(16, 10))
        self._brand.grid_columnconfigure(1, weight=1)
        logo = theme.app_icon_photo(30)
        self._logo_label = ctk.CTkLabel(self._brand, image=logo, text="")
        self._logo_label.grid(row=0, column=0)
        self._brand_label = ctk.CTkLabel(
            self._brand, text="MeTube", font=(theme.FONT_FAMILY, 17, "bold"),
            text_color=TEXT,
        )
        self._brand_label.grid(row=0, column=1, sticky="w", padx=(8, 0))

        # Nav items
        self._items = {}
        specs = (
            ("queue", "play", "Queue", lambda: self.app.show_view("queue")),
            ("history", "clock", "History", lambda: self.app.show_view("history")),
            ("settings", "gear", "Settings", lambda: self.app.show_view("settings")),
        )
        row = 1
        for key, icon, label, command in specs:
            item = NavItem(self, icon, label, command, self._collapsed)
            item.grid(row=row, column=0, sticky="ew", padx=8, pady=2)
            self._items[key] = item
            row += 1

        self.grid_rowconfigure(4, weight=1)  # spacer

        # Bottom: collapse toggle + version
        self._bottom = ctk.CTkFrame(self, fg_color="transparent")
        self._bottom.grid(row=5, column=0, sticky="ew", padx=10, pady=12)
        self._bottom.grid_columnconfigure(1, weight=1)
        self._toggle = ctk.CTkLabel(self._bottom, text="", width=30, height=30, cursor="hand2")
        self._toggle.grid(row=0, column=0, sticky="w")
        self._toggle.bind("<Button-1>", lambda _e: self.toggle())
        self._version = ctk.CTkLabel(
            self._bottom, text="v2.0", font=FONT_TINY, text_color=MUTED, anchor="w"
        )
        self._version.grid(row=0, column=1, sticky="e")

    # ------------------------------------------------------------------
    def toggle(self) -> None:
        self.apply_collapse(not self._collapsed, save=True)

    def apply_collapse(self, collapsed: bool, save: bool = True) -> None:
        self._collapsed = bool(collapsed)
        width = NARROW if self._collapsed else WIDE
        self.configure(width=width)
        for item in self._items.values():
            item.set_collapsed(self._collapsed)
        if self._collapsed:
            self._brand_label.grid_remove()
            self._version.grid_remove()
            self._version.configure(text="")
            chevron = theme.tinted_icon("chevron-right", 20, MUTED)
        else:
            self._brand_label.grid()
            self._version.configure(text="v2.0")
            self._version.grid()
            chevron = theme.tinted_icon("chevron-left", 20, MUTED)
        self._toggle.configure(image=chevron)
        if save:
            self.app.settings["sidebar_collapsed"] = self._collapsed
            from .. import settings as settings_module

            settings_module.save_settings(self.app.settings)

    def set_active(self, name: str) -> None:
        for key, item in self._items.items():
            item.set_active(key == name)
        if self._collapsed:
            from ..ui.widgets import Tooltip

            hints = {"queue": "Queue", "history": "History", "settings": "Settings"}
            for key, item in self._items.items():
                Tooltip(item._icon_label, hints[key])
