"""Reusable MeTube 2.0 widgets (Ember design).

Tooltip, GradientButton (rounded amber gradient primary), Chip (quick-pick
pill), IconToggle row helper, designed empty state, toasts and the placeholder
textbox + thumbnail loader carried over from 1.0.
"""

from __future__ import annotations

import logging
import os
import threading
import tkinter as tk
from pathlib import Path

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageOps

from .. import theme
from ..theme import (
    ACCENT,
    ACCENT_DIM,
    ACCENT_HOVER,
    ACCENT_SOFT,
    BORDER,
    CARD,
    CARD_HOVER,
    FAILURE,
    FONT_BADGE,
    FONT_BODY,
    FONT_BUTTON,
    FONT_HEADING,
    FONT_SMALL,
    INPUT,
    MUTED,
    TEXT,
)

log = logging.getLogger("metube.ui.widgets")

PLACEHOLDER_TAG = "_metube_placeholder"


# ---------------------------------------------------------------------------
# Tooltip
# ---------------------------------------------------------------------------
class Tooltip:
    """Small bordered tooltip that follows its widget (pure Tk, cheap)."""

    def __init__(self, widget: tk.Widget, text: str, delay: int = 500):
        self._widget = widget
        self._text = text
        self._delay = delay
        self._job: str | None = None
        self._tip: tk.Toplevel | None = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")
        widget.bind("<Destroy>", lambda _e: self._hide(), add="+")

    def set_text(self, text: str) -> None:
        self._text = text

    def _schedule(self, _event=None) -> None:
        self._cancel()
        self._job = self._widget.after(self._delay, self._show)

    def _cancel(self) -> None:
        if self._job is not None:
            try:
                self._widget.after_cancel(self._job)
            except Exception:  # noqa: BLE001
                pass
            self._job = None

    def _show(self) -> None:
        if self._tip is not None or not self._text:
            return
        try:
            x = self._widget.winfo_rootx() + self._widget.winfo_width() // 2
            y = self._widget.winfo_rooty() - 8
            self._tip = tw = tk.Toplevel(self._widget)
            tw.wm_overrideredirect(True)
            label = tk.Label(
                tw,
                text=self._text,
                justify="left",
                background="#26241B",
                foreground=TEXT,
                font=(theme.FONT_FAMILY, 10),
                relief="solid",
                borderwidth=1,
                highlightthickness=1,
                highlightbackground=BORDER,
                padx=8,
                pady=4,
            )
            label.pack()
            tw.update_idletasks()
            tw.wm_geometry(f"+{max(0, x - tw.winfo_width() // 2)}+{max(0, y - tw.winfo_height())}")
            tw.attributes("-topmost", True)
        except Exception:  # noqa: BLE001 - tooltips are cosmetic
            self._tip = None

    def _hide(self, _event=None) -> None:
        self._cancel()
        if self._tip is not None:
            try:
                self._tip.destroy()
            except Exception:  # noqa: BLE001
                pass
            self._tip = None


# ---------------------------------------------------------------------------
# GradientButton - rounded amber-gradient primary action
# ---------------------------------------------------------------------------
def _hex_to_rgb(color) -> tuple:
    if isinstance(color, str):
        color = color.lstrip("#")
        return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))
    return tuple(color[:3])


def _gradient_image(width: int, height: int, top=(251, 191, 36), bottom=(217, 119, 6), radius=None) -> Image.Image:
    top = _hex_to_rgb(top)
    bottom = _hex_to_rgb(bottom)
    width = max(2, int(width))
    height = max(2, int(height))
    base = Image.new("RGB", (width, height))
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(width):
            base.putpixel((x, y), color)
    mask = Image.new("L", (width, height), 0)
    from PIL import ImageDraw

    radius = radius if radius is not None else height // 2
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), radius=radius, fill=255)
    out = base.convert("RGBA")
    out.putalpha(mask)
    return out


class GradientButton(ctk.CTkFrame):
    """Primary button with a subtle vertical amber gradient.

    The label is baked into the rendered gradient image (PIL), so there are no
    Tk transparency artefacts.  ``configure(text=…, state=…, command=…)``
    works like CTkButton.  Hover swaps in a pre-rendered darker gradient.
    """

    def __init__(self, master, text: str = "", command=None, height: int = 40,
                 width: int = 170, font=None, **kwargs):
        super().__init__(master, fg_color="transparent", width=width, height=height,
                         corner_radius=height // 2, **kwargs)
        self._command = command
        self._height = height
        self._width = width
        self._font_px = 13 if font is None else int(font[1])
        self._state = "normal"
        self._text = text
        self._hovering = False
        self.grid_propagate(False)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._bg = ctk.CTkLabel(self, text="")
        self._bg.grid(row=0, column=0, sticky="nsew")
        self._render()
        for widget in (self, self._bg):
            widget.bind("<Enter>", self._on_enter, add="+")
            widget.bind("<Leave>", self._on_leave, add="+")
            widget.bind("<Button-1>", self._on_click, add="+")

    # ------------------------------------------------------------------
    def _font(self):
        from .. import config

        path = config.resource_path("assets/fonts/Inter-SemiBold.ttf")
        try:
            from PIL import ImageFont

            return ImageFont.truetype(str(path), self._font_px)
        except Exception:  # noqa: BLE001
            from PIL import ImageFont

            return ImageFont.load_default()

    def _render(self) -> None:
        hover = self._hovering and self._state == "normal"
        if self._state == "disabled":
            top, bottom = (58, 52, 44), (40, 36, 33)
            text_color = (154, 149, 139)
        elif hover:
            top, bottom = (251, 191, 36), (180, 83, 9)
            text_color = (26, 18, 6)
        else:
            top, bottom = (251, 191, 36), (217, 119, 6)
            text_color = (26, 18, 6)
        image = _gradient_image(self._width, self._height, top, bottom)
        draw = ImageDraw.Draw(image)
        font = self._font()
        # Center the text (bbox includes ascender padding; nudge by descent).
        left, top_, right, bottom_ = draw.textbbox((0, 0), self._text, font=font)
        text_w = right - left
        text_h = bottom_ - top_
        x = (self._width - text_w) / 2 - left
        y = (self._height - text_h) / 2 - top_
        draw.text((x, y), self._text, font=font, fill=text_color)
        self._bg.configure(image=ctk.CTkImage(light_image=image,
                                              size=(self._width, self._height)))

    def _on_enter(self, _e=None) -> None:
        self._hovering = True
        self._render()
        try:
            self.configure(cursor="hand2")
        except Exception:  # noqa: BLE001
            pass

    def _on_leave(self, _e=None) -> None:
        self._hovering = False
        self._render()

    def _on_click(self, _e=None) -> None:
        if self._state != "normal":
            return
        if self._command:
            self._command()

    def set_text(self, text: str) -> None:
        self._text = text
        self._render()

    def configure(self, **kwargs):  # noqa: A003 - mimic CTk API
        if "text" in kwargs:
            self.set_text(kwargs.pop("text"))
        if "state" in kwargs:
            self._state = kwargs.pop("state")
            self._render()
        if "command" in kwargs:
            self._command = kwargs.pop("command")
        if "width" in kwargs:
            self._width = int(kwargs.pop("width"))
            self.configure(width=self._width)
            self._render()
        if kwargs:
            super().configure(**kwargs)

    def state(self, descriptor=None):  # noqa: A003 - keep Tk-compatible name
        if descriptor is not None:
            self.configure(state=descriptor)
        return self._state


# ---------------------------------------------------------------------------
# Ghost button (secondary outline) and Chip
# ---------------------------------------------------------------------------
def ghost_button(master, text: str, command=None, width: int = 120, height: int = 32,
                 danger: bool = False, font=None) -> ctk.CTkButton:
    if danger:
        return ctk.CTkButton(
            master, text=text, command=command, width=width, height=height,
            font=font or FONT_BUTTON, fg_color="transparent", hover_color="#3A2420",
            border_width=1, border_color="#7A3B2E", text_color=FAILURE,
            corner_radius=8,
        )
    return ctk.CTkButton(
        master, text=text, command=command, width=width, height=height,
        font=font or FONT_BUTTON, fg_color="transparent", hover_color=CARD_HOVER,
        border_width=1, border_color=BORDER, text_color=TEXT,
        corner_radius=8,
    )


class Chip(ctk.CTkButton):
    """Quick-pick preset pill; highlighted when its preset is active."""

    def __init__(self, master, text: str, command=None):
        super().__init__(
            master, text=text, command=command, width=110, height=30,
            font=FONT_SMALL, corner_radius=15, border_width=1,
            fg_color="transparent", hover_color=CARD_HOVER,
            border_color=BORDER, text_color=MUTED,
        )

    def set_active(self, active: bool) -> None:
        if active:
            self.configure(
                fg_color="#2A2113", border_color=ACCENT, text_color=ACCENT,
                hover_color="#33281A",
            )
        else:
            self.configure(
                fg_color="transparent", border_color=BORDER, text_color=MUTED,
                hover_color=CARD_HOVER,
            )


# ---------------------------------------------------------------------------
# Placeholder textbox / thumbnail loader (carried from 1.0)
# ---------------------------------------------------------------------------
class PlaceholderTextbox(ctk.CTkTextbox):
    """CTkTextbox with a real placeholder (muted, never returned by get_input)."""

    def __init__(self, master, placeholder: str = "", **kwargs):
        kwargs.setdefault("wrap", "word")
        kwargs.setdefault("fg_color", INPUT)
        kwargs.setdefault("border_color", BORDER)
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("text_color", TEXT)
        super().__init__(master, **kwargs)
        self._placeholder = placeholder
        self._showing_placeholder = False
        try:
            self.tag_config(PLACEHOLDER_TAG, foreground=MUTED)
        except Exception:  # noqa: BLE001
            log.debug("could not configure placeholder tag", exc_info=True)
        self.bind("<FocusIn>", self._on_focus_in, add="+")
        self.bind("<FocusOut>", self._on_focus_out, add="+")
        self.after(80, self.show_placeholder)

    def _raw_text(self) -> str:
        return super().get("1.0", "end-1c")

    def show_placeholder(self) -> None:
        if self._showing_placeholder:
            return
        if self._raw_text().strip():
            return
        self.delete("1.0", "end")
        self.insert("1.0", self._placeholder, PLACEHOLDER_TAG)
        self._showing_placeholder = True

    def hide_placeholder(self) -> None:
        if not self._showing_placeholder:
            return
        self.delete("1.0", "end")
        self._showing_placeholder = False

    def _on_focus_in(self, _event=None) -> None:
        if self._showing_placeholder:
            self.hide_placeholder()

    def _on_focus_out(self, _event=None) -> None:
        if not self._raw_text().strip():
            self.show_placeholder()

    def get_input(self) -> str:
        if self._showing_placeholder:
            return ""
        return self._raw_text().strip()

    def clear_input(self) -> None:
        self._showing_placeholder = False
        self.delete("1.0", "end")
        self.show_placeholder()

    def set_placeholder(self, text: str) -> None:
        self._placeholder = text
        if self._showing_placeholder:
            self.delete("1.0", "end")
            self._showing_placeholder = False
            self.show_placeholder()


class ThumbnailLoader:
    """Loads thumbnails off-thread and hands PIL images back via the event queue."""

    def __init__(self, events, size: tuple[int, int] = (128, 72)) -> None:
        self.events = events
        self.size = size
        self._inflight: set[str] = set()
        self._lock = threading.Lock()

    def request(self, item_id: str, path: str) -> None:
        if not path or not Path(path).is_file():
            return
        with self._lock:
            if path in self._inflight:
                return
            self._inflight.add(path)
        threading.Thread(
            target=self._load, args=(item_id, path), name="ThumbLoader", daemon=True
        ).start()

    def _load(self, item_id: str, path: str) -> None:
        image = None
        try:
            with Image.open(path) as raw:
                rgb = raw.convert("RGB")
                image = ImageOps.fit(rgb, self.size, method=Image.LANCZOS)
        except Exception:  # noqa: BLE001
            log.debug("thumbnail load failed: %s", path, exc_info=True)
        finally:
            with self._lock:
                self._inflight.discard(path)
        try:
            self.events.put_nowait(
                {"type": "thumb_ready", "id": item_id, "path": path, "image": image}
            )
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------------------
# Toast
# ---------------------------------------------------------------------------
class Toast(ctk.CTkToplevel):
    """Transient message; fades in/out, positioned clear of the input box.

    On Windows the toast is click-through (WS_EX_TRANSPARENT).  On Linux we
    instead pin it to the TOP of the window so it never sits over the paste
    box or buttons - the 1.0 bug of an overlay eating clicks cannot happen.
    """

    FADE_MS = 40

    def __init__(self, master) -> None:
        super().__init__(master)
        self._master_window = master
        self._hide_job = None
        self._fade_job = None
        self.withdraw()
        try:
            self.overrideredirect(True)
            self.attributes("-topmost", True)
        except tk.TclError:
            log.debug("could not make the toast borderless", exc_info=True)
        self.configure(fg_color="#23211A")
        self._label = ctk.CTkLabel(self, text="", font=FONT_BODY, text_color=TEXT)
        self._label.pack(padx=18, pady=10)
        self._alpha = 0.0
        if os.name == "nt":
            self._make_click_through()

    def _make_click_through(self) -> None:
        if os.name != "nt":
            return
        try:
            import ctypes

            GWL_EXSTYLE = -20
            WS_EX_LAYERED = 0x00080000
            WS_EX_TRANSPARENT = 0x00000020
            LWA_ALPHA = 0x00000002
            user32 = ctypes.windll.user32
            handles = [int(self.winfo_id())]
            parent = int(user32.GetParent(handles[0]) or 0)
            if parent:
                handles.append(parent)
            for handle in handles:
                style = user32.GetWindowLongW(handle, GWL_EXSTYLE)
                if not style & WS_EX_TRANSPARENT:
                    user32.SetWindowLongW(
                        handle, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT
                    )
                user32.SetLayeredWindowAttributes(handle, 0, 255, LWA_ALPHA)
        except Exception:  # noqa: BLE001
            log.debug("could not make the toast click-through", exc_info=True)

    # ------------------------------------------------------------------
    def show(self, text: str, duration: int = 3200) -> None:
        self._label.configure(text=text)
        self.update_idletasks()
        try:
            master = self._master_window
            width = master.winfo_width()
            height = master.winfo_height()
            x = master.winfo_rootx() + max(0, (width - self.winfo_reqwidth()) // 2)
            if os.name == "nt":
                y = master.winfo_rooty() + height - self.winfo_reqheight() - 16
            else:
                # Top-centre on Linux: cannot click-through there, so keep the
                # toast away from the paste box and the action buttons.
                y = master.winfo_rooty() + 6
            self.geometry(f"+{max(0, x)}+{max(0, y)}")
        except Exception:  # noqa: BLE001
            log.debug("could not position the toast", exc_info=True)
        try:
            self._fade_in()
            self.lift()
        except tk.TclError:
            log.debug("could not show the toast", exc_info=True)
        if os.name == "nt":
            self._make_click_through()
            self.after(60, self._make_click_through)
        if self._hide_job is not None:
            try:
                self.after_cancel(self._hide_job)
            except Exception:  # noqa: BLE001
                pass
        self._hide_job = self.after(duration, self._fade_out)

    def _fade_in(self) -> None:
        try:
            self.deiconify()
            self.attributes("-alpha", 0.0)
        except tk.TclError:
            return
        self._alpha = 0.0
        self._animate_alpha(0.96, step=+0.16)

    def _fade_out(self) -> None:
        self._hide_job = None
        self._animate_alpha(0.0, step=-0.16, then=self.hide)

    def _animate_alpha(self, target: float, step: float, then=None) -> None:
        if self._fade_job is not None:
            try:
                self.after_cancel(self._fade_job)
            except Exception:  # noqa: BLE001
                pass
            self._fade_job = None

        def tick() -> None:
            self._alpha = min(1.0, max(0.0, self._alpha + step))
            try:
                self.attributes("-alpha", self._alpha)
            except tk.TclError:
                return
            done = self._alpha >= target if step > 0 else self._alpha <= target
            if done:
                self._fade_job = None
                if then:
                    then()
            else:
                self._fade_job = self.after(self.FADE_MS, tick)

        tick()

    def hide(self) -> None:
        try:
            self.withdraw()
        except tk.TclError:
            pass


# ---------------------------------------------------------------------------
# Designed empty state
# ---------------------------------------------------------------------------
class EmptyState(ctk.CTkFrame):
    """Big soft glyph + heading + hints for an empty queue/list."""

    def __init__(self, master, heading: str, hint: str, icon: str = "play"):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        glyph = theme.tinted_icon(icon, 84, "#2C2A31")
        ctk.CTkLabel(self, image=glyph, text="").grid(row=0, column=0, pady=(48, 18))
        ctk.CTkLabel(
            self, text=heading, font=FONT_HEADING, text_color=MUTED
        ).grid(row=1, column=0)
        ctk.CTkLabel(
            self, text=hint, font=FONT_SMALL, text_color="#6E6A61", justify="center"
        ).grid(row=2, column=0, pady=(6, 48))
