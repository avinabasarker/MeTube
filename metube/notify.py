"""Queue-finish desktop notification (cross-platform).

Windows : winotify toast
Linux   : notify-send (libnotify), silently skipped when unavailable
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess

log = logging.getLogger("metube.notify")


def queue_finished(completed: int, failed: int, enabled: bool = True) -> bool:
    """Show the aggregate desktop notification. Returns True when shown."""
    if not enabled or (completed + failed) <= 0:
        return False
    message = f"Queue finished: {completed} completed, {failed} failed."
    if os.name == "nt":
        try:
            from winotify import Notification

            toast = Notification(
                app_id="MeTube",
                title="MeTube",
                msg=message,
                duration="short",
            )
            toast.show()
            log.info("toast shown: %s", message)
            return True
        except Exception:  # noqa: BLE001 - notifications must never break the app
            log.warning("could not raise winotify toast", exc_info=True)
            return False
    binary = shutil.which("notify-send")
    if binary is None:
        log.debug("notify-send not available - skipping notification")
        return False
    try:
        subprocess.Popen(
            [
                binary,
                "--app-name", "MeTube",
                "--expire-time", "6000",
                "MeTube",
                message,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        log.info("notification sent: %s", message)
        return True
    except Exception:  # noqa: BLE001
        log.warning("could not send notification", exc_info=True)
        return False
