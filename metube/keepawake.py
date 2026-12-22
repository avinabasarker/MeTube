"""Keep-awake guard (cross-platform).

Windows : SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
Linux   : a ``systemd-inhibit`` child process holds an idle/sleep inhibitor
          for as long as a download runs.

Acquired when the first download becomes active, released when the last one
finishes.  Every call is idempotent and safe on any platform.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import threading

log = logging.getLogger("metube.keepawake")

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001

_acquired = False
_enabled = True
_inhibit_proc: subprocess.Popen | None = None
_lock = threading.Lock()


def set_enabled(enabled: bool) -> None:
    global _enabled
    _enabled = bool(enabled)


def is_acquired() -> bool:
    return _acquired


def _call_windows(flags: int) -> None:
    try:
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(flags)
    except Exception:  # pragma: no cover - non Windows
        pass


def _start_systemd_inhibit() -> subprocess.Popen | None:
    """Hold an idle:sleep inhibitor via a systemd-inhibit child process."""
    binary = shutil.which("systemd-inhibit")
    if binary is None:
        log.debug("systemd-inhibit not available - keep-awake is a no-op")
        return None
    try:
        return subprocess.Popen(
            [
                binary,
                "--who", "MeTube",
                "--why", "Downloading media",
                "--what", "idle:sleep",
                "--mode", "block",
                "sleep", "infinity",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
        )
    except OSError:
        log.debug("could not spawn systemd-inhibit", exc_info=True)
        return None


def acquire() -> None:
    global _acquired, _inhibit_proc
    with _lock:
        if _acquired or not _enabled:
            return
        _acquired = True
        if os.name == "nt":
            _call_windows(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        else:
            _inhibit_proc = _start_systemd_inhibit()
        log.info("keep-awake ACQUIRED (queue active)")


def release() -> None:
    global _acquired, _inhibit_proc
    with _lock:
        if not _acquired:
            return
        _acquired = False
        if os.name == "nt":
            _call_windows(ES_CONTINUOUS)
        else:
            proc = _inhibit_proc
            _inhibit_proc = None
        if os.name != "nt" and proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:  # noqa: BLE001
                try:
                    proc.kill()
                except Exception:  # noqa: BLE001
                    pass
        log.info("keep-awake RELEASED (queue idle)")
