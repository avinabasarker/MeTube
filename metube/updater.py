"""yt-dlp auto-updater (daily, atomic, validated).

The check avoids the GitHub REST API entirely (it is aggressively
rate-limited for anonymous callers): the redirect target of
``releases/latest/download/<asset>`` carries the version tag, e.g.

    https://github.com/yt-dlp/yt-dlp/releases/download/2025.01.26/yt-dlp_linux

Update flow (never blocks the UI, all failures are non-fatal):
  1. read the installed version (``yt-dlp --version``)
  2. read the latest tag from the redirect header
  3. identical -> record last-check date, done
  4. otherwise download the matching asset into a temp file,
     chmod +x (POSIX), validate it (--version) and atomically replace
  5. if the file is busy (Windows: a download is running), the new binary is
     parked as ``<name>.new`` and applied on the next launch
"""

from __future__ import annotations

import datetime as _dt
import logging
import os
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

from . import binaries, config
from .utils import NO_WINDOW, safe_move

log = logging.getLogger("metube.updater")

_USER_AGENT = "MeTube/2.0 (+https://github.com/avinabasarker/MeTube)"
_REDIRECT_TIMEOUT = 30


def _asset_name() -> str:
    return binaries.YTDLP_URL.rsplit("/", 1)[-1]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect handler that stops at the first hop (302) and surfaces it."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        return None


def fetch_latest_version() -> str | None:
    """Latest yt-dlp release tag, read from the release-redirect Location.

    The first hop of ``releases/latest/download/<asset>`` is
    ``releases/download/<tag>/<asset>`` - no REST API, no rate limit.
    Returns None on any failure (offline, blocked, GitHub hiccup).
    """
    url = binaries.YTDLP_URL
    try:
        request = urllib.request.Request(
            url, headers={"User-Agent": _USER_AGENT}, method="HEAD"
        )
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            opened = opener.open(request, timeout=_REDIRECT_TIMEOUT)
            location = opened.geturl()
            opened.close()
        except urllib.error.HTTPError as exc:
            location = exc.headers.get("Location", "") if exc.headers else ""
        if not location:
            return _fetch_latest_version_fallback()
        tag = _tag_from_url(location)
        if not tag:
            return _fetch_latest_version_fallback()
        return tag
    except Exception:  # noqa: BLE001 - updater is best effort
        log.debug("redirect probe failed", exc_info=True)
        return None


def _tag_from_url(url: str) -> str | None:
    for marker, index in (("/download/", 1), ("/releases/tag/", 1)):
        if marker in url:
            tail = url.split(marker, 1)[1]
            parts = tail.split("/")
            if parts and parts[0]:
                return parts[0]
    return None


def _fetch_latest_version_fallback() -> str | None:
    try:
        request = urllib.request.Request(
            "https://github.com/yt-dlp/yt-dlp/releases/latest",
            headers={"User-Agent": _USER_AGENT},
        )
        with urllib.request.urlopen(request, timeout=_REDIRECT_TIMEOUT) as response:
            final_url = response.geturl()
        return _tag_from_url(final_url)
    except Exception:  # noqa: BLE001
        log.debug("latest-page probe failed", exc_info=True)
        return None


def installed_version() -> str | None:
    path = binaries.resolve_binary(binaries.YTDLP_NAME)
    if path is None:
        return None
    try:
        proc = subprocess.run(
            [str(path), "--version"],
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=NO_WINDOW,
        )
        value = (proc.stdout or "").strip().splitlines()
        if proc.returncode == 0 and value:
            return value[0].strip()
    except Exception:  # noqa: BLE001
        log.debug("installed version probe failed", exc_info=True)
    return None


def _compare(current: str, latest: str) -> int:
    """Compare release tags; yt-dlp tags are calendar dates (YYYY.MM.DD)."""
    if current == latest:
        return 0
    try:
        cur_parts = [int(p) for p in current.split(".")]
        new_parts = [int(p) for p in latest.split(".")]
        if len(cur_parts) == 3 and len(new_parts) == 3:
            if new_parts > cur_parts:
                return 1
            if new_parts < cur_parts:
                return -1
    except ValueError:
        pass
    return 1 if current != latest else 0


def _download_to(url: str, target: Path, on_status: Callable[[str], None]) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response, open(target, "wb") as fh:
        total = int(response.headers.get("Content-Length") or 0)
        read = 0
        on_status(f"Downloading yt-dlp {total // (1024 * 1024)} MB…")
        while True:
            chunk = response.read(256 * 1024)
            if not chunk:
                break
            fh.write(chunk)
            read += len(chunk)
            if total:
                on_status(f"Downloading yt-dlp… {read * 100 // total}%")


def _apply_update(
    on_status: Callable[[str], None]
) -> tuple[bool, str]:
    """Download + validate + atomically replace the yt-dlp binary."""
    dest_dir = config.data_bin_dir()
    dest_dir.mkdir(parents=True, exist_ok=True)
    temp = dest_dir / (binaries.YTDLP_NAME + ".update")
    try:
        _download_to(binaries.YTDLP_URL, temp, on_status)
        if os.name != "nt":
            try:
                temp.chmod(0o755)
            except OSError:
                pass
        proc = subprocess.run(
            [str(temp), "--version"],
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=NO_WINDOW,
        )
        version_line = (proc.stdout or "").strip().splitlines()[0] if (
            proc.stdout or ""
        ).strip() else ""
        if proc.returncode != 0:
            temp.unlink(missing_ok=True)
            return False, "The downloaded yt-dlp failed validation - keeping the old one."
        target = dest_dir / binaries.YTDLP_NAME
        try:
            os.replace(temp, target)
            parked = ""
        except PermissionError:
            # Windows: the binary is running. Park it; applied on next launch.
            parked_path = dest_dir / (binaries.YTDLP_NAME + ".new")
            safe_move(temp, parked_path)
            parked = " It will activate the next time you start MeTube."
        return True, f"yt-dlp updated to {version_line}.{parked}"
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def _apply_parked_update() -> None:
    """Replace a busy Windows binary parked from a previous session."""
    dest_dir = config.data_bin_dir()
    parked = dest_dir / (binaries.YTDLP_NAME + ".new")
    if not parked.is_file():
        return
    target = dest_dir / binaries.YTDLP_NAME
    if not target.exists():
        safe_move(parked, target)
        return
    try:
        os.replace(parked, target)
        log.info("parked yt-dlp update applied")
    except PermissionError:
        pass


def run_update(
    on_status: Callable[[str], None],
    on_done: Callable[[bool, str], None],
    manual: bool = False,
) -> threading.Thread:
    """Full check-and-update pass on a daemon thread."""

    def _worker() -> None:
        try:
            if not manual:
                _apply_parked_update()
            current = installed_version()
            if current is None:
                on_done(False, "yt-dlp is not installed yet.")
                return
            on_status("Checking for updates…")
            latest = fetch_latest_version()
            if latest is None:
                on_done(False, "" if not manual else "Could not reach GitHub to check.")
                return
            if _compare(current, latest) <= 0:
                on_done(True, f"yt-dlp {current} is up to date.")
                return
            on_status(f"Updating yt-dlp {current} -> {latest}…")
            ok, message = _apply_update(on_status)
            on_done(ok, message)
        except Exception as exc:  # noqa: BLE001 - updater must never crash the app
            log.exception("update worker failed")
            on_done(False, f"Update failed: {exc}")

    thread = threading.Thread(target=_worker, name="YtdlpUpdater", daemon=True)
    thread.start()
    return thread


