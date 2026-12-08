"""Engine binaries: resolution, validation, bootstrap (cross-platform).

Resolution order:
  1. ``<app_dir>/bin/<name>``
  2. ``<data_dir>/bin/<name>``
  3. missing -> bootstrap (auto-download) or manual instructions

Engine sources (official GitHub release assets only):
  Windows : yt-dlp.exe                       ffmpeg-master-latest-win64-gpl.zip
  Linux   : yt-dlp_linux / yt-dlp_linux_aarch64
            ffmpeg-master-latest-linux64-gpl.tar.xz / linuxarm64

Everything is validated by running the real ``--version``/``-version``
commands after download; on POSIX the exec bit is fixed automatically.
"""

from __future__ import annotations

import errno
import http.client
import logging
import os
import platform
import shutil
import socket
import ssl
import subprocess
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from . import config
from .utils import NO_WINDOW, free_space_bytes, human_mb, safe_move

log = logging.getLogger("metube.binaries")

IS_WINDOWS = os.name == "nt"


def _is_aarch64() -> bool:
    machine = (platform.machine() or "").lower()
    return machine in ("aarch64", "arm64")


if IS_WINDOWS:
    YTDLP_NAME = "yt-dlp.exe"
    FFMPEG_NAME = "ffmpeg.exe"
    FFPROBE_NAME = "ffprobe.exe"
    YTDLP_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
    FFMPEG_URL = (
        "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/"
        "ffmpeg-master-latest-win64-gpl.zip"
    )
    DENO_NAME = "deno.exe"
    DENO_URL = (
        "https://github.com/denoland/deno/releases/latest/download/"
        "deno-x86_64-pc-windows-msvc.zip"
    )
else:
    YTDLP_NAME = "yt-dlp"
    FFMPEG_NAME = "ffmpeg"
    FFPROBE_NAME = "ffprobe"
    if _is_aarch64():
        YTDLP_URL = (
            "https://github.com/yt-dlp/yt-dlp/releases/latest/download/"
            "yt-dlp_linux_aarch64"
        )
        FFMPEG_URL = (
            "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/"
            "ffmpeg-master-latest-linuxarm64-gpl.tar.xz"
        )
        DENO_URL = (
            "https://github.com/denoland/deno/releases/latest/download/"
            "deno-aarch64-unknown-linux-gnu.zip"
        )
    else:
        YTDLP_URL = (
            "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp_linux"
        )
        FFMPEG_URL = (
            "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/"
            "ffmpeg-master-latest-linux64-gpl.tar.xz"
        )
        DENO_URL = (
            "https://github.com/denoland/deno/releases/latest/download/"
            "deno-x86_64-unknown-linux-gnu.zip"
        )
    DENO_NAME = "deno"

BINARY_NAMES = (YTDLP_NAME, FFMPEG_NAME, FFPROBE_NAME)

_USER_AGENT = "MeTube/2.0 (+https://github.com/avinabasarker/MeTube)"

# One ~200 MB archive over a busy CDN will occasionally see a 5xx or a dropped
# socket; those are worth another try, a bad URL or a TLS failure is not.
DOWNLOAD_ATTEMPTS = 4
RETRYABLE_HTTP_CODES = {408, 429, 500, 502, 503, 504}
RETRY_BACKOFF_SECONDS = 2.0

MIN_BOOTSTRAP_FREE_BYTES = 400 * 1024 * 1024
ARCHIVE_FREE_BYTES = 300 * 1024 * 1024

MANUAL_INSTRUCTIONS = (
    f'Create a folder named "bin" next to the MeTube executable and place '
    f"these three files inside it, named exactly: {YTDLP_NAME}, {FFMPEG_NAME}, "
    f"{FFPROBE_NAME}.\n\n"
    f"Get them from:\n  yt-dlp: {YTDLP_URL}\n  ffmpeg: {FFMPEG_URL}\n\n"
    "Then restart MeTube."
)


def _fix_exec_bits(path: Path) -> None:
    if os.name != "nt":
        try:
            path.chmod(0o755)
        except OSError:
            log.warning("could not set the exec bit on %s", path, exc_info=True)


# --------------------------------------------------------------------------
# resolution
# --------------------------------------------------------------------------
def _candidates(name: str) -> list[Path]:
    return [config.bundled_bin_dir() / name, config.data_bin_dir() / name]


def resolve_binary(name: str) -> Path | None:
    for candidate in _candidates(name):
        if candidate.is_file():
            return candidate
    return None


def resolve_all() -> dict[str, Path | None]:
    return {name: resolve_binary(name) for name in BINARY_NAMES}


def is_complete() -> bool:
    return all(resolve_binary(name) is not None for name in BINARY_NAMES)


def ffmpeg_location() -> str:
    """Directory handed to yt-dlp's --ffmpeg-location."""
    found = resolve_binary(FFMPEG_NAME)
    if found is not None:
        return str(found.parent)
    return str(config.bundled_bin_dir())


def js_runtime_path() -> Path | None:
    """The deno to hand yt-dlp: next to the engine first, then PATH.

    A copy in the app's bin folder is what MeTube installs itself; a user who
    already has deno on PATH must not be asked to download a second one.
    """
    found = resolve_binary(DENO_NAME)
    if found is not None:
        return found
    for name in (DENO_NAME, "deno"):
        located = shutil.which(name)
        if located:
            return Path(located)
    return None


def has_js_runtime() -> bool:
    """True when a deno binary is available for YouTube's JS challenge."""
    return js_runtime_path() is not None


def js_runtime_version() -> str:
    """The installed deno's version, or "" when it is missing or broken."""
    path = js_runtime_path()
    if path is None:
        return ""
    code, output = _run(path, ["--version"], timeout=15)
    first = output.strip().splitlines()[0] if output.strip() else ""
    return first if code == 0 else "damaged"


def js_runtime_args() -> list[str]:
    """``--js-runtimes`` for the deno yt-dlp should use, or [].

    Without one, a cookie download gets storyboards instead of media, because
    the cookie clients need YouTube's ``n`` challenge solved.  The path is
    always passed explicitly so a copy next to the engine is found too.
    """
    path = js_runtime_path()
    return ["--js-runtimes", f"deno:{path}"] if path is not None else []


def _run(exe: Path, args: list[str], timeout: int = 20) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            [str(exe), *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def validate_all() -> dict[str, tuple[bool, str]]:
    """Run the real version commands; non-zero exit / missing file = invalid."""
    results: dict[str, tuple[bool, str]] = {}
    checks = {
        YTDLP_NAME: ["--version"],
        FFMPEG_NAME: ["-version"],
        FFPROBE_NAME: ["-version"],
    }
    for name, args in checks.items():
        path = resolve_binary(name)
        if path is None:
            results[name] = (False, "not found")
            continue
        if os.name != "nt" and not os.access(path, os.X_OK):
            _fix_exec_bits(path)
        code, output = _run(path, args)
        first = output.strip().splitlines()[0] if output.strip() else ""
        results[name] = (code == 0, first)
    return results


def version_info() -> dict[str, str]:
    """Friendly version map for the Settings screen (empty when missing)."""
    info: dict[str, str] = {}
    for name in BINARY_NAMES:
        path = resolve_binary(name)
        if path is None:
            info[name] = "not installed"
            continue
        args = ["--version"] if "yt" in name.lower() else ["-version"]
        code, output = _run(path, args, timeout=25)
        first = output.strip().splitlines()[0] if output.strip() else ""
        info[name] = first if code == 0 else "damaged"
    return info


# --------------------------------------------------------------------------
# download + bootstrap
# --------------------------------------------------------------------------
def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in RETRYABLE_HTTP_CODES
    if isinstance(exc, urllib.error.URLError):
        reason = exc.reason
        if isinstance(reason, ssl.SSLCertVerificationError):
            return False
        return True
    return isinstance(
        exc, (socket.timeout, http.client.HTTPException, ConnectionError, TimeoutError)
    )


def _download(url: str, target: Path, on_progress: Callable[[str], None]) -> None:
    """Download ``url`` to ``target``, retrying transient network failures."""
    first_error: BaseException | None = None
    for attempt in range(1, DOWNLOAD_ATTEMPTS + 1):
        try:
            _download_once(url, target, on_progress)
            return
        except Exception as exc:  # noqa: BLE001 - re-raised below when final
            if first_error is None:
                first_error = exc
            if attempt == DOWNLOAD_ATTEMPTS or not _is_retryable(exc):
                raise
            delay = RETRY_BACKOFF_SECONDS * attempt
            log.warning(
                "download of %s failed (attempt %d/%d): %s; retrying in %.0fs",
                url,
                attempt,
                DOWNLOAD_ATTEMPTS,
                exc,
                delay,
            )
            on_progress(
                f"Download interrupted, retrying ({attempt + 1}/{DOWNLOAD_ATTEMPTS})…"
            )
            time.sleep(delay)
    raise first_error  # pragma: no cover - loop always returns or raises


def _download_once(url: str, target: Path, on_progress: Callable[[str], None]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response, open(target, "wb") as fh:
        total = int(response.headers.get("Content-Length") or 0)
        read = 0
        on_progress(f"Downloading {target.name}…")
        while True:
            chunk = response.read(256 * 1024)
            if not chunk:
                break
            fh.write(chunk)
            read += len(chunk)
            if total:
                on_progress(f"Downloading {target.name}… {read * 100 // total}%")


def _extract_ffmpeg(archive_path: Path, dest_dir: Path) -> None:
    """Extract ffmpeg/ffprobe by basename from the platform archive.

    Never assumes the internal layout: GitHub nests them in a ``bin/`` folder
    inside a versioned directory.  On POSIX the exec bit is applied.
    """
    wanted = {FFMPEG_NAME, FFPROBE_NAME}
    found: set[str] = set()
    dest_dir.mkdir(parents=True, exist_ok=True)

    if zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path) as archive:
            for entry in archive.namelist():
                base = os.path.basename(entry)
                if base in wanted and base not in found:
                    with archive.open(entry) as src, open(dest_dir / base, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    found.add(base)
    elif tarfile.is_tarfile(archive_path):
        with tarfile.open(archive_path, "r:*") as archive:
            for member in archive.getmembers():
                if not member.isfile():
                    continue
                base = os.path.basename(member.name)
                if base in wanted and base not in found:
                    with archive.extractfile(member) as src, open(dest_dir / base, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    found.add(base)
    else:
        raise RuntimeError(f"Unknown archive format: {archive_path.name}")

    missing = wanted - found
    if missing:
        raise RuntimeError(f"Archive did not contain: {', '.join(sorted(missing))}")
    if os.name != "nt":
        for base in found:
            _fix_exec_bits(dest_dir / base)


def download_engine_into(
    dest_dir: Path, on_progress: Callable[[str], None]
) -> None:
    """Download yt-dlp + ffmpeg into ``dest_dir`` with safe moves."""
    dest_dir = Path(dest_dir)
    free = free_space_bytes(dest_dir if dest_dir.exists() else dest_dir.parent)
    if free is not None and free < MIN_BOOTSTRAP_FREE_BYTES:
        raise RuntimeError(
            "Not enough free disk space: "
            f"{human_mb(free)} left where MeTube stores its data ({dest_dir}), "
            f"the engine needs about {human_mb(MIN_BOOTSTRAP_FREE_BYTES)}. Free "
            "some space, then use Settings -> Re-download components."
        )
    temp_dir = Path(tempfile.mkdtemp(prefix="metube_boot_"))
    temp_free = free_space_bytes(temp_dir)
    if temp_free is not None and temp_free < ARCHIVE_FREE_BYTES:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise RuntimeError(
            "Not enough free disk space in the temporary folder "
            f"({human_mb(temp_free)} left): the download needs about "
            f"{human_mb(ARCHIVE_FREE_BYTES)} there. Free some space, then use "
            "Settings -> Re-download components."
        )
    try:
        ytdlp_tmp = temp_dir / YTDLP_NAME
        _download(YTDLP_URL, ytdlp_tmp, on_progress)
        _fix_exec_bits(ytdlp_tmp)
        safe_move(ytdlp_tmp, dest_dir / YTDLP_NAME)

        archive_name = "ffmpeg.zip" if IS_WINDOWS else "ffmpeg.tar.xz"
        archive_tmp = temp_dir / archive_name
        _download(FFMPEG_URL, archive_tmp, on_progress)
        on_progress("Extracting ffmpeg…")
        extract_dir = temp_dir / "extract"
        _extract_ffmpeg(archive_tmp, extract_dir)
        for name in (FFMPEG_NAME, FFPROBE_NAME):
            safe_move(extract_dir / name, dest_dir / name)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _extract_deno(archive_path: Path, dest: Path) -> None:
    """Pull ``deno``/``deno.exe`` out of the release zip (it sits at the root)."""
    with zipfile.ZipFile(archive_path) as archive:
        for entry in archive.namelist():
            if os.path.basename(entry) == DENO_NAME:
                with archive.open(entry) as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                _fix_exec_bits(dest)
                return
    raise RuntimeError(f"Archive did not contain {DENO_NAME}")


def download_js_runtime_into(
    dest_dir: Path, on_progress: Callable[[str], None]
) -> None:
    """Download deno, the runtime that solves YouTube's JavaScript challenge."""
    dest_dir = Path(dest_dir)
    temp_dir = Path(tempfile.mkdtemp(prefix="metube_js_"))
    try:
        archive = temp_dir / "deno.zip"
        _download(DENO_URL, archive, on_progress)
        on_progress("Extracting the JavaScript runtime…")
        _extract_deno(archive, temp_dir / DENO_NAME)
        safe_move(temp_dir / DENO_NAME, dest_dir / DENO_NAME)
        log.info("javascript runtime installed: %s", dest_dir / DENO_NAME)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def bootstrap_js_runtime(
    on_progress: Callable[[str], None], on_done: Callable[[bool, str], None]
) -> threading.Thread:
    """Fetch deno on a daemon thread; never blocks the UI."""

    def _worker() -> None:
        ok = False
        message = ""
        try:
            on_progress("Preparing cookie support (JavaScript runtime)…")
            download_js_runtime_into(config.data_bin_dir(), on_progress)
            path = resolve_binary(DENO_NAME)
            code, output = _run(path, ["--version"]) if path else (1, "missing")
            ok = code == 0
            message = (
                "Cookie support ready"
                if ok
                else "The JavaScript runtime failed validation."
            )
            log.info("js runtime bootstrap ok=%s: %s", ok, output.strip().splitlines()[:1])
        except Exception as exc:  # noqa: BLE001 - reported to the caller
            message = str(exc) or exc.__class__.__name__
            log.error("js runtime bootstrap failed: %s", message, exc_info=True)
        finally:
            try:
                on_done(ok, message)
            except Exception:  # noqa: BLE001
                log.exception("js runtime on_done callback failed")

    thread = threading.Thread(target=_worker, name="JsRuntimeBootstrap", daemon=True)
    thread.start()
    return thread


def bootstrap(
    on_progress: Callable[[str], None], on_done: Callable[[bool, str], None]
) -> threading.Thread:
    """Run the bootstrap on a daemon thread. Never blocks the UI."""

    def _worker() -> None:
        ok = False
        message = ""
        try:
            on_progress("Preparing engine…")
            download_engine_into(config.data_bin_dir(), on_progress)
            results = validate_all()
            ok = all(passed for passed, _ in results.values())
            message = "Engine ready" if ok else "One or more engine files failed validation."
            log.info("bootstrap finished ok=%s results=%s", ok, results)
        except Exception as exc:  # noqa: BLE001 - reported to the UI
            if isinstance(exc, urllib.error.HTTPError):
                message = f"Download failed (HTTP {exc.code})."
            elif isinstance(exc, ssl.SSLError):
                message = "Download failed (TLS/SSL error)."
            elif isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
                message = (
                    "Not enough free disk space to unpack the engine. Free some "
                    "space, then use Settings -> Re-download components."
                )
            elif isinstance(exc, OSError):
                message = f"Disk/network error: {exc}"
            else:
                message = str(exc) or exc.__class__.__name__
            log.error("bootstrap failed: %s", message, exc_info=True)
        finally:
            try:
                on_done(ok, message)
            except Exception:  # noqa: BLE001
                log.exception("bootstrap on_done callback failed")

    thread = threading.Thread(target=_worker, name="BootstrapThread", daemon=True)
    thread.start()
    return thread
