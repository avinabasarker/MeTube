"""Single-instance guard (cross-platform).

Windows : a named mutex (who is first) + a named event (wake the first).
POSIX   : an flock-ed lock file inside the data dir (who is first) + a small
          unix-domain socket the second instance connects to, so the running
          window can be brought to the front.
"""

from __future__ import annotations

import logging
import os
import socket
import threading
from pathlib import Path

from . import config

log = logging.getLogger("metube.single_instance")

IS_WINDOWS = os.name == "nt"

# Platform-only imports belong in the branches below.  ``fcntl`` does not exist
# on Windows, and ``ctypes.wintypes`` cannot be imported off Windows (it raises
# ``ValueError: _type_ 'v' not supported`` while defining VARIANT_BOOL), so
# either one at module level aborts startup on the other OS before a window or
# a single log line exists.
_lock_fd = None
_listener: socket.socket | None = None
_listener_lock = threading.Lock()
_SHOW_COOKIE = b"show"

ERROR_ALREADY_EXISTS = 183
WAIT_OBJECT_0 = 0x00000000
EVENT_MODIFY_STATE = 0x0002
SYNCHRONIZE = 0x00100000

_mutex_handle = None
_event_handle = None

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32.CreateMutexW.restype = wintypes.HANDLE
    _kernel32.CreateEventW.argtypes = [
        wintypes.LPVOID,
        wintypes.BOOL,
        wintypes.BOOL,
        wintypes.LPCWSTR,
    ]
    _kernel32.CreateEventW.restype = wintypes.HANDLE
    _kernel32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32.OpenEventW.restype = wintypes.HANDLE
    _kernel32.SetEvent.argtypes = [wintypes.HANDLE]
    _kernel32.SetEvent.restype = wintypes.BOOL
    _kernel32.ResetEvent.argtypes = [wintypes.HANDLE]
    _kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _kernel32.WaitForSingleObject.restype = wintypes.DWORD
    # Without argtypes a HANDLE is passed as a C int and truncated on 64-bit
    # Windows.
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL
else:
    import fcntl


def _socket_path() -> str:
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    base = Path(runtime) if runtime and os.path.isdir(runtime) else Path("/tmp")
    directory = base / "metube"
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError:
        directory = Path("/tmp")
    # Isolate per-user so two users on one machine never collide.
    return str(directory / f"show-{os.getuid()}.sock")


# ------------------------------------------------------------------- Windows
def _win_acquire() -> bool:
    global _mutex_handle, _event_handle
    ctypes.set_last_error(0)
    _mutex_handle = _kernel32.CreateMutexW(None, True, config.SINGLE_INSTANCE_MUTEX)
    already = ctypes.get_last_error() == ERROR_ALREADY_EXISTS
    _event_handle = _kernel32.CreateEventW(
        None, False, False, config.SINGLE_INSTANCE_EVENT
    )
    return not already


def _win_signal() -> None:
    handle = _kernel32.OpenEventW(
        EVENT_MODIFY_STATE | SYNCHRONIZE, False, config.SINGLE_INSTANCE_EVENT
    )
    if handle:
        try:
            _kernel32.SetEvent(handle)
        finally:
            _kernel32.CloseHandle(handle)


def _win_poll() -> bool:
    if not _event_handle:
        return False
    result = _kernel32.WaitForSingleObject(_event_handle, 0)
    if result == WAIT_OBJECT_0:
        _kernel32.ResetEvent(_event_handle)
        log.info("second-instance signal received")
        return True
    return False


# --------------------------------------------------------------------- POSIX
def _posix_acquire() -> bool:
    """Try to lock <data_dir>/metube.lock; False when another instance has it."""
    global _lock_fd, _listener
    try:
        config.data_dir().mkdir(parents=True, exist_ok=True)
        path = config.data_dir() / "metube.lock"
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        os.ftruncate(fd, 0)
        os.write(fd, str(os.getpid()).encode())
        _lock_fd = fd
        _open_listener()
        return True
    except Exception:  # noqa: BLE001 - never block startup over the guard
        log.debug("posix single-instance guard failed", exc_info=True)
        return True


def _open_listener() -> None:
    """Listen on a small unix socket so a second instance can wake us."""
    global _listener
    with _listener_lock:
        if _listener is not None:
            return
        path = _socket_path()
        try:
            try:
                os.unlink(path)
            except OSError:
                pass
            server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            server.bind(path)
            server.listen(2)
            server.setblocking(False)
            _listener = server
        except OSError:
            log.debug("could not open the wake-up socket", exc_info=True)


def _posix_signal() -> None:
    try:
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        client.settimeout(1.0)
        client.connect(_socket_path())
        client.sendall(_SHOW_COOKIE)
        client.close()
    except OSError:
        log.debug("could not signal the running instance", exc_info=True)


def _posix_poll() -> bool:
    with _listener_lock:
        server = _listener
    if server is None:
        return False
    shown = False
    try:
        while True:
            conn, _ = server.accept()
            with conn:
                try:
                    if conn.recv(16) == _SHOW_COOKIE:
                        shown = True
                except OSError:
                    pass
    except BlockingIOError:
        pass
    except OSError:
        pass
    if shown:
        log.info("second-instance signal received")
    return shown


# ----------------------------------------------------------------- public API
def acquire() -> bool:
    """Return True when we are the first instance."""
    if IS_WINDOWS:
        return _win_acquire()
    return _posix_acquire()


def signal_existing_instance() -> None:
    """Tell the running instance to show itself, then exit."""
    if IS_WINDOWS:
        _win_signal()
    else:
        _posix_signal()


def poll_signal() -> bool:
    """Non-blocking check of the wake-up signal (call from the Tk poller)."""
    if IS_WINDOWS:
        return _win_poll()
    return _posix_poll()


def cleanup() -> None:
    """Release whichever guard this process took (called on shutdown)."""
    global _lock_fd, _listener, _mutex_handle, _event_handle
    if IS_WINDOWS:
        for handle in (_event_handle, _mutex_handle):
            if handle:
                _kernel32.CloseHandle(handle)
        _event_handle = None
        _mutex_handle = None
        return
    with _listener_lock:
        if _listener is not None:
            try:
                _listener.close()
            except OSError:
                pass
            _listener = None
            try:
                os.unlink(_socket_path())
            except OSError:
                pass
    if _lock_fd is not None:
        try:
            fcntl.flock(_lock_fd, fcntl.LOCK_UN)
            os.close(_lock_fd)
        except OSError:
            pass
        _lock_fd = None
