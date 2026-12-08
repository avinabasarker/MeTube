"""Bundled Inter font installation.

Tk cannot load TTF files from disk directly, so we make the family visible to
the OS font subsystem *before* the Tk root is created:

  Windows : ``AddFontResourceExW(path, FR_PRIVATE, 0)`` per file - private to
            this process, no admin rights, effective immediately.
  Linux   : copy the TTFs into ``~/.local/share/fonts/MeTube/`` and run
            ``fc-cache -f`` on that directory; fontconfig picks them up when
            Tk initialises (same process works because Tk queries fontconfig
            at display init).

If anything fails the theme falls back to a system family; the app never
blocks on fonts.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path

from . import config

log = logging.getLogger("metube.fonts")

FONT_FILES = (
    "Inter-Regular.ttf",
    "Inter-Medium.ttf",
    "Inter-SemiBold.ttf",
    "Inter-Bold.ttf",
)

IS_WINDOWS = os.name == "nt"


def bundled_fonts_dir() -> Path:
    return config.resource_path("assets/fonts")


def _install_windows() -> None:
    try:
        import ctypes

        FR_PRIVATE = 0x10
        for name in FONT_FILES:
            path = bundled_fonts_dir() / name
            if path.is_file():
                ctypes.windll.gdi32.AddFontResourceExW(str(path), FR_PRIVATE, 0)
        log.info("Inter fonts registered privately for this process")
    except Exception:  # noqa: BLE001
        log.debug("private font registration failed", exc_info=True)


def _install_linux() -> None:
    fonts_root = Path.home() / ".local" / "share" / "fonts" / "MeTube"
    try:
        fonts_root.mkdir(parents=True, exist_ok=True)
        copied = False
        for name in FONT_FILES:
            source = bundled_fonts_dir() / name
            target = fonts_root / name
            if not source.is_file():
                continue
            if not target.is_file() or target.stat().st_size != source.stat().st_size:
                shutil.copy2(source, target)
            copied = True
        if not copied:
            return
        fc_cache = shutil.which("fc-cache")
        if fc_cache:
            subprocess.run(
                [fc_cache, "-f", str(fonts_root)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
            )
        log.info("Inter fonts installed to %s", fonts_root)
    except Exception:  # noqa: BLE001
        log.debug("linux font install failed", exc_info=True)


def ensure_fonts() -> None:
    """Install the bundled Inter family before Tk starts (best effort)."""
    if IS_WINDOWS:
        _install_windows()
    else:
        _install_linux()
