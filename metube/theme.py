"""Ember design system: palette, typography, motion constants.

One source of truth for every colour and font tuple in the app.  Fonts are
(tuples) built by :func:`build_fonts` after the bundled Inter family has been
installed; the UI must call :func:`init_fonts` before creating widgets.
"""

from __future__ import annotations

import tkinter.font as tkfont
from tkinter import PhotoImage

# ---------------------------------------------------------------------------
# Ember palette - near-black with warm grays and an amber accent.
# ---------------------------------------------------------------------------
BG = "#101012"          # window background
SIDEBAR = "#161519"     # navigation rail
SIDEBAR_HOVER = "#201E24"
CARD = "#1B1A1F"        # cards
CARD_HOVER = "#232027"
INPUT = "#171619"       # entry / textbox surfaces
INPUT_HOVER = "#1E1C22"
BORDER = "#2C2A31"      # hairline borders
BORDER_STRONG = "#3A3740"
ACCENT = "#F59E0B"      # ember amber
ACCENT_HOVER = "#D97706"
ACCENT_SOFT = "#FBBF24" # gradient partner for ACCENT
ACCENT_DIM = "#7C5210"  # disabled primary
TEXT = "#ECEAE4"        # warm white
MUTED = "#9A958B"       # warm gray
SUCCESS = "#34D399"
FAILURE = "#F87171"
WARNING = "#FBBF24"

# Fallback families tried (in order) when bundled Inter is unavailable.
FONT_FALLBACKS = ("Inter", "Segoe UI", "Noto Sans", "Ubuntu", "DejaVu Sans",
                  "Cantarell", "SF Pro Text", "Helvetica")

FONT_FAMILY = "Inter"
_fonts_ready = False

FONT_TITLE = ("Inter", 20, "bold")
FONT_HEADING = ("Inter", 14, "bold")
FONT_BODY = ("Inter", 13)
FONT_SMALL = ("Inter", 11)
FONT_TINY = ("Inter", 10)
FONT_BUTTON = ("Inter", 12, "bold")
FONT_BADGE = ("Inter", 10, "bold")
FONT_ICON = ("Inter", 16, "bold")


def build_fonts(family: str) -> None:
    """(Re)build every font tuple against ``family``."""
    global FONT_FAMILY, FONT_TITLE, FONT_HEADING, FONT_BODY, FONT_SMALL
    global FONT_TINY, FONT_BUTTON, FONT_BADGE, FONT_ICON
    FONT_FAMILY = family
    FONT_TITLE = (family, 20, "bold")
    FONT_HEADING = (family, 14, "bold")
    FONT_BODY = (family, 13)
    FONT_SMALL = (family, 11)
    FONT_TINY = (family, 10)
    FONT_BUTTON = (family, 12, "bold")
    FONT_BADGE = (family, 10, "bold")
    FONT_ICON = (family, 16, "bold")


def init_fonts(root) -> str:
    """Pick the best available family (bundled Inter preferred) and rebuild.

    When Tk is built without fontconfig (rare core-fonts builds), the family
    list is tiny; we then take the default font's real family so the tuple
    fonts never reference a named font.
    """
    global _fonts_ready
    families = set(tkfont.families(root=root))
    chosen = None
    for candidate in FONT_FALLBACKS:
        if candidate in families:
            chosen = candidate
            break
    if chosen is None:
        try:
            chosen = tkfont.nametofont("TkDefaultFont").actual("family")
        except Exception:  # noqa: BLE001
            chosen = "TkDefaultFont"
    build_fonts(chosen)
    _fonts_ready = True
    return chosen


# ---------------------------------------------------------------------------
# status colours
# ---------------------------------------------------------------------------
def status_color(status: str) -> str:
    if not status:
        return TEXT
    if status.startswith("Completed"):
        return SUCCESS
    if status.startswith("Failed"):
        return FAILURE
    if status == "Cancelled":
        return MUTED
    if status == "Paused":
        return WARNING
    if status.startswith(("Starting", "Retrying", "Cooling")):
        return WARNING
    if status.startswith(("Downloading", "Converting")):
        return ACCENT
    return TEXT


def status_edge_color(status: str) -> str:
    """Colour of the 3px card edge strip for a status."""
    if status.startswith("Completed"):
        return SUCCESS
    if status.startswith("Failed"):
        return FAILURE
    if status == "Cancelled":
        return BORDER_STRONG
    if status == "Paused":
        return WARNING
    if status.startswith(("Starting", "Retrying", "Cooling", "Converting")):
        return WARNING
    return ACCENT


# ---------------------------------------------------------------------------
# icon assets (loaded once, recoloured on demand)
# ---------------------------------------------------------------------------
_ICON_CACHE: dict[tuple, PhotoImage] = {}
_PIL_CACHE: dict[str, "object"] = {}


def _pil_glyph(name: str, size: int):
    """Load a UI glyph PNG via PIL and resize (cached)."""
    from pathlib import Path

    from PIL import Image

    key = (name, size)
    if key in _PIL_CACHE:
        return _PIL_CACHE[key]
    path = Path(__file__).resolve().parent.parent / "assets" / "icons" / "ui" / f"{name}.png"
    with Image.open(path) as raw:
        image = raw.convert("RGBA").resize((size, size), Image.LANCZOS)
    _PIL_CACHE[key] = image
    return image


def tinted_icon(name: str, size: int, color: str):
    """A Tk PhotoImage of a UI glyph recoloured to ``color`` (cached)."""
    from PIL import Image

    key = (name, size, color)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    base = _pil_glyph(name, size).copy()
    rgb = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
    pixels = base.load()
    for y in range(base.height):
        for x in range(base.width):
            r, g, b, a = pixels[x, y]
            if a:
                pixels[x, y] = (rgb[0], rgb[1], rgb[2], a)
    from customtkinter import CTkImage

    image = CTkImage(light_image=base, size=(size, size))
    _ICON_CACHE[key] = image
    return image


def app_icon_photo(size: int = 256):
    """The app icon as a CTkImage (for iconphoto / about panels)."""
    from PIL import Image

    key = ("__appicon__", size)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / "assets" / "icons" / "app_256.png"
    if not path.exists():
        path = Path(__file__).resolve().parent.parent / "assets" / "icons" / "app.png"
    with Image.open(path) as raw:
        image = raw.convert("RGBA").resize((size, size), Image.LANCZOS)
    from customtkinter import CTkImage

    ctk_image = CTkImage(light_image=image, size=(size, size))
    _ICON_CACHE[key] = ctk_image
    return ctk_image
