"""Settings persistence (atomic) and defaults - MeTube 2.0."""

from __future__ import annotations

from typing import Any

from . import config
from .utils import read_json, write_json

COOKIE_BROWSERS = (
    "None",
    "firefox",
    "chrome",
    "chromium",
    "brave",
    "edge",
    "vivaldi",
    "librewolf",
    "opera",
)

COOKIE_LABELS = {
    "None": "Off — no cookies",
    "firefox": "Firefox",
    "chrome": "Chrome",
    "chromium": "Chromium",
    "brave": "Brave",
    "edge": "Edge",
    "vivaldi": "Vivaldi",
    "librewolf": "LibreWolf",
    "opera": "Opera",
}

DEFAULTS: dict[str, Any] = {
    # --- core (v1.0 compatibility) ---
    "first_run": True,
    "download_folder": "",
    "default_format": "MP3",
    "default_quality": "Best Available",
    "delay_min": 3,
    "delay_max": 5,
    "auto_update_ytdlp": True,
    "finish_notification": True,
    "keep_awake": True,
    # --- engine ---
    "parallel_downloads": 1,
    "queue_mode": "manual",          # "manual" = press Start, "auto" = old behaviour
    "subtitles_enabled": False,
    "subtitle_langs": "en",
    "cookies_browser": "None",
    # unset | accepted | declined | failed - see app.js_runtime_action
    "js_runtime_state": "unset",
    "archive_enabled": False,
    "auto_retry_on_launch": False,
    # --- organisation ---
    "download_subfolders": True,
    # --- feedback ---
    "finish_sound": True,
    # --- appearance / window ---
    "sidebar_collapsed": False,
    "remember_window": True,
    "window_geometry": "",
    # --- internal bookkeeping ---
    "last_ytdlp_check": "",
}


class Settings:
    """Dict-like settings bag with attribute access."""

    def __init__(self, data: dict[str, Any] | None = None):
        merged = dict(DEFAULTS)
        if isinstance(data, dict):
            merged.update({k: v for k, v in data.items() if k in DEFAULTS})
        self._data = merged

    # -- dict-ish ------------------------------------------------------
    def __getitem__(self, key: str) -> Any:
        return self._data[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self._data[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def as_dict(self) -> dict[str, Any]:
        return dict(self._data)

    # -- typed accessors ----------------------------------------------
    @property
    def download_folder(self) -> str:
        return str(self._data.get("download_folder") or "")

    @property
    def delay_min(self) -> int:
        try:
            return int(self._data.get("delay_min", 3))
        except (TypeError, ValueError):
            return 3

    @property
    def delay_max(self) -> int:
        try:
            return int(self._data.get("delay_max", 5))
        except (TypeError, ValueError):
            return 5

    @property
    def default_format(self) -> str:
        value = str(self._data.get("default_format") or "MP3")
        return value if value in ("MP3", "M4A", "MP4") else "MP3"

    @property
    def default_quality(self) -> str:
        return str(self._data.get("default_quality") or "Best Available")

    @property
    def parallel_downloads(self) -> int:
        try:
            value = int(self._data.get("parallel_downloads", 1))
        except (TypeError, ValueError):
            return 1
        return max(1, min(4, value))

    @property
    def queue_mode(self) -> str:
        value = str(self._data.get("queue_mode") or "manual")
        return value if value in ("manual", "auto") else "manual"

    @property
    def cookies_browser(self) -> str:
        value = str(self._data.get("cookies_browser") or "None")
        return value if value in COOKIE_BROWSERS else "None"

    @property
    def subtitle_langs(self) -> str:
        raw = str(self._data.get("subtitle_langs") or "en")
        # yt-dlp accepts comma-separated language codes; keep it clean.
        parts = [p.strip().lower() for p in raw.replace(";", ",").split(",") if p.strip()]
        return ",".join(parts) if parts else "en"

    def validated_delays(self) -> tuple[int, int]:
        low = self.delay_min
        high = self.delay_max
        if low < 2:
            low = 2
        if high < low:
            high = low
        return low, high


def settings_exist() -> bool:
    """First run <=> settings.json absent."""
    return config.settings_path().exists()


def load_settings() -> Settings:
    if not settings_exist():
        return Settings()
    raw = read_json(config.settings_path(), {})
    return Settings(raw if isinstance(raw, dict) else {})


def save_settings(settings: Settings | dict[str, Any]) -> None:
    data = settings.as_dict() if isinstance(settings, Settings) else dict(settings)
    write_json(config.settings_path(), data)


def reset_for_first_run() -> None:
    """Reset settings (Settings screen button): remove the file."""
    try:
        config.settings_path().unlink(missing_ok=True)
    except OSError:
        pass
