"""Generate every visual asset for MeTube 2.0 (Ember design).

Outputs into project/assets/:
  icons/app.png          512px app icon (rounded square, amber gradient play)
  icons/app_256.png      256px copy (desktop entries)
  icons/icon.ico         multi-size Windows icon
  icons/tray.png         64px tray icon (transparent, glyph only)
  icons/ui/*.png         neutral-gray UI glyphs recolored at runtime:
                         play, clock, gear, chevron-left, chevron-right,
                         pause, retry, folder, open, dismiss, drag, plus
  fonts/…                (downloaded separately, not touched here)
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ASSETS = Path(__file__).resolve().parent.parent / "assets"
ICONS = ASSETS / "icons"
UI = ICONS / "ui"

ACCENT_TOP = (245, 158, 11)    # #F59E0B
ACCENT_BOT = (180, 83, 9)      # #B45309
BG_TOP = (44, 38, 26)          # warm dark
BG_BOT = (16, 16, 18)          # #101012
NEUTRAL = (154, 149, 139)      # #9A958B muted (recolor source)

SS = 4  # supersample factor
WHITE = (255, 255, 255, 255)
BLACK = (0, 0, 0, 255)


def _linear_gradient(size, top, bottom):
    width, height = size
    image = Image.new("RGB", (width, height))
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(
            int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)
        )
        for x in range(width):
            image.putpixel((x, y), color)
    return image


def _radial_tint(base, center, radius, color, strength=0.35):
    """Soft radial highlight overlay."""
    width, height = base.size
    overlay = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(overlay)
    draw.ellipse(
        (center[0] - radius, center[1] - radius, center[0] + radius, center[1] + radius),
        fill=int(255 * strength),
    )
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius / 3))
    tint = Image.new("RGB", (width, height), color)
    base.paste(Image.composite(tint, base, overlay), (0, 0))
    return base


def _rounded_mask(size, radius):
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return mask


def make_app_icon(final: int = 512) -> Image.Image:
    size = final * SS
    radius = int(size * 0.22)

    base = _linear_gradient((size, size), BG_TOP, BG_BOT)
    base = _radial_tint(base, (size * 0.5, size * 0.28), size * 0.55, ACCENT_TOP, 0.16)

    mask = _rounded_mask((size, size), radius)
    icon = base.convert("RGBA")
    icon.putalpha(mask)

    # Thin warm border inside the rounded square.
    draw = ImageDraw.Draw(icon)
    inset = max(1, int(size * 0.018))
    border_color = (245, 158, 11, 90)
    draw.rounded_rectangle(
        (inset, inset, size - inset, size - inset),
        radius=radius - inset,
        outline=border_color,
        width=max(1, int(size * 0.006)),
    )

    # Play triangle with vertical amber gradient.
    triangle = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    t_draw = ImageDraw.Draw(triangle)
    cx, cy = size * 0.535, size * 0.5
    half_w = size * 0.17
    half_h = size * 0.21
    points = [
        (cx - half_w * 0.85, cy - half_h),
        (cx - half_w * 0.85, cy + half_h),
        (cx + half_w * 1.05, cy),
    ]
    t_draw.polygon(points, fill=(255, 255, 255, 255))

    gradient = _linear_gradient((size, size), ACCENT_TOP, ACCENT_BOT).convert("RGBA")
    gradient.putalpha(triangle.split()[3])
    icon.alpha_composite(gradient)

    # Drop the unused mask image (kept for clarity).
    del mask

    return icon.resize((final, final), Image.LANCZOS)


def make_tray_icon(final: int = 64) -> Image.Image:
    """Glyph-only tray icon: amber rounded square + white play."""
    size = final * SS
    radius = int(size * 0.28)
    base = _linear_gradient((size, size), ACCENT_TOP, ACCENT_BOT).convert("RGBA")
    mask = _rounded_mask((size, size), radius)
    base.putalpha(mask)
    draw = ImageDraw.Draw(base)
    cx, cy = size * 0.54, size * 0.5
    half_w = size * 0.16
    half_h = size * 0.2
    draw.polygon(
        [
            (cx - half_w * 0.9, cy - half_h),
            (cx - half_w * 0.9, cy + half_h),
            (cx + half_w * 1.05, cy),
        ],
        fill=(255, 255, 255, 255),
    )
    return base.resize((final, final), Image.LANCZOS)


GLYPHS: dict[str, callable] = {}


def _glyph_play(draw: ImageDraw.ImageDraw, s: int):
    draw.polygon([(s * 0.30, s * 0.18), (s * 0.30, s * 0.82), (s * 0.82, s * 0.5)], fill=WHITE)


def _glyph_pause(draw: ImageDraw.ImageDraw, s: int):
    w = s * 0.16
    draw.rounded_rectangle((s * 0.26, s * 0.22, s * 0.26 + w, s * 0.78), radius=w / 2, fill=WHITE)
    draw.rounded_rectangle((s * 0.58, s * 0.22, s * 0.58 + w, s * 0.78), radius=w / 2, fill=WHITE)


def _glyph_retry(draw: ImageDraw.ImageDraw, s: int):
    box = (s * 0.16, s * 0.16, s * 0.84, s * 0.84)
    draw.arc(box, start=300, end=230, fill=WHITE, width=int(s * 0.09))
    # arrow head
    draw.polygon(
        [(s * 0.70, s * 0.12), (s * 0.86, s * 0.28), (s * 0.62, s * 0.30)], fill=WHITE
    )


def _glyph_folder(draw: ImageDraw.ImageDraw, s: int):
    draw.rounded_rectangle(
        (s * 0.14, s * 0.30, s * 0.86, s * 0.78), radius=s * 0.08, fill=WHITE
    )
    draw.polygon(
        [
            (s * 0.14, s * 0.30),
            (s * 0.38, s * 0.30),
            (s * 0.44, s * 0.22),
            (s * 0.14, s * 0.22),
        ],
        fill=WHITE,
    )


def _glyph_open(draw: ImageDraw.ImageDraw, s: int):
    # Play-in-square style "open file"
    draw.rounded_rectangle(
        (s * 0.14, s * 0.14, s * 0.86, s * 0.86), radius=s * 0.1, outline=WHITE, width=int(s * 0.07)
    )
    draw.polygon([(s * 0.40, s * 0.32), (s * 0.40, s * 0.68), (s * 0.70, s * 0.5)], fill=WHITE)


def _glyph_dismiss(draw: ImageDraw.ImageDraw, s: int):
    w = int(s * 0.09)
    draw.line((s * 0.24, s * 0.24, s * 0.76, s * 0.76), fill=WHITE, width=w)
    draw.line((s * 0.76, s * 0.24, s * 0.24, s * 0.76), fill=WHITE, width=w)


def _glyph_clock(draw: ImageDraw.ImageDraw, s: int):
    draw.ellipse(
        (s * 0.14, s * 0.14, s * 0.86, s * 0.86), outline=WHITE, width=int(s * 0.08)
    )
    draw.line((s * 0.5, s * 0.5, s * 0.5, s * 0.28), fill=WHITE, width=int(s * 0.07))
    draw.line((s * 0.5, s * 0.5, s * 0.68, s * 0.58), fill=WHITE, width=int(s * 0.07))


def _glyph_gear(draw: ImageDraw.ImageDraw, s: int):
    cx, cy = s * 0.5, s * 0.5
    teeth = 8
    r_out = s * 0.42
    r_in = s * 0.30
    points = []
    for i in range(teeth * 2):
        angle = math.pi * i / teeth
        radius = r_out if i % 2 == 0 else r_in
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    draw.polygon(points, fill=WHITE)
    draw.ellipse(
        (cx - s * 0.14, cy - s * 0.14, cx + s * 0.14, cy + s * 0.14), fill=BLACK
    )


def _glyph_chevron_left(draw: ImageDraw.ImageDraw, s: int):
    w = int(s * 0.10)
    draw.line((s * 0.62, s * 0.22, s * 0.36, s * 0.5), fill=WHITE, width=w)
    draw.line((s * 0.36, s * 0.5, s * 0.62, s * 0.78), fill=WHITE, width=w)


def _glyph_chevron_right(draw: ImageDraw.ImageDraw, s: int):
    w = int(s * 0.10)
    draw.line((s * 0.38, s * 0.22, s * 0.64, s * 0.5), fill=WHITE, width=w)
    draw.line((s * 0.64, s * 0.5, s * 0.38, s * 0.78), fill=WHITE, width=w)


def _glyph_drag(draw: ImageDraw.ImageDraw, s: int):
    r = int(s * 0.055)
    for row in (0.30, 0.5, 0.70):
        for col in (0.34, 0.5, 0.66):
            x, y = s * col, s * row
            draw.ellipse((x - r, y - r, x + r, y + r), fill=WHITE)


def _glyph_plus(draw: ImageDraw.ImageDraw, s: int):
    w = int(s * 0.10)
    draw.line((s * 0.5, s * 0.22, s * 0.5, s * 0.78), fill=WHITE, width=w)
    draw.line((s * 0.22, s * 0.5, s * 0.78, s * 0.5), fill=WHITE, width=w)


GLYPHS = {
    "play": _glyph_play,
    "pause": _glyph_pause,
    "retry": _glyph_retry,
    "folder": _glyph_folder,
    "open": _glyph_open,
    "dismiss": _glyph_dismiss,
    "clock": _glyph_clock,
    "gear": _glyph_gear,
    "chevron-left": _glyph_chevron_left,
    "chevron-right": _glyph_chevron_right,
    "drag": _glyph_drag,
    "plus": _glyph_plus,
}


def _recolor(image: Image.Image, color: tuple) -> Image.Image:
    """Replace the RGB of every non-transparent pixel with ``color``."""
    pixels = image.load()
    for y in range(image.height):
        for x in range(image.width):
            r, g, b, a = pixels[x, y]
            if a:
                pixels[x, y] = (color[0], color[1], color[2], a)
    return image


def make_ui_glyphs(px: int = 48) -> None:
    UI.mkdir(parents=True, exist_ok=True)
    for name, painter in GLYPHS.items():
        size = px * SS
        image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        painter(draw, size)
        image = _recolor(image, NEUTRAL + (255,))
        image = image.resize((px, px), Image.LANCZOS)
        image.save(UI / f"{name}.png")


def main() -> int:
    ICONS.mkdir(parents=True, exist_ok=True)
    app = make_app_icon(512)
    app.save(ICONS / "app.png")
    app.resize((256, 256), Image.LANCZOS).save(ICONS / "app_256.png")
    sizes = [16, 24, 32, 48, 64, 128, 256]
    ico_frames = [make_app_icon(s) for s in sizes]
    ico_frames[-1].save(ICONS / "icon.ico", format="ICO", sizes=[(s, s) for s in sizes],
                        append_images=ico_frames[:-1])
    make_tray_icon(64).save(ICONS / "tray.png")
    make_ui_glyphs(48)
    print("assets written to", ASSETS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
