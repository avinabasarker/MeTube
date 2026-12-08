"""MeTube 2.0 app-level integration test (Xvfb + real engine).

    Xvfb :99 ... ; DISPLAY=:99 python3 scripts/app_integration_test.py

Boots the real App with the real engine in <project>/bin, adds two sample
downloads, presses Start (manual mode), waits for the queue to finish and
screenshots the running and completed states.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = Path(tempfile.mkdtemp(prefix="metube_appint_"))
os.environ["METUBE_DATA_DIR"] = str(_TMP)
SHOTS = Path("/tmp/render")
SHOTS.mkdir(exist_ok=True)

MP3_URL = "https://download.samplelib.com/mp3/sample-6s.mp3"
MP4_URL = "https://download.samplelib.com/mp4/sample-5s.mp4"


def grab(name: str) -> None:
    try:
        from PIL import ImageGrab

        image = ImageGrab.grab(xdisplay=os.environ.get("DISPLAY", ":99"))
        image.save(SHOTS / f"{name}.png")
        print(f"shot: {name}.png", flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"screenshot failed ({name}): {exc}")


def pump(app, seconds: float) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.update()
        time.sleep(0.05)


def main() -> int:
    from metube import settings as settings_module
    from app import App

    settings_module.save_settings(
        {
            "first_run": False,
            "download_folder": str(_TMP / "downloads"),
            "queue_mode": "manual",
            "parallel_downloads": 2,
            "delay_min": 2,
            "delay_max": 3,
            "download_subfolders": True,
            "archive_enabled": True,
        }
    )

    failures: list[str] = []

    def expect(name: str, condition: bool, detail: str = "") -> None:
        if condition:
            print(f"OK   {name}")
        else:
            failures.append(name)
            print(f"FAIL {name}  {detail}")

    app = App(skip_modals=True, autostart=True)
    pump(app, 1.0)

    # The engine binaries live in project/bin -> validation runs at startup
    deadline = time.time() + 30
    while time.time() < deadline and not app.engine_ready:
        pump(app, 0.2)
    expect("engine ready from bin/", app.engine_ready)

    app.add_links_from_text(MP3_URL)
    pump(app, 1.0)
    # Switch the format picker to MP4 for the second item
    queue_view = app._views["queue"]
    queue_view.format_menu.set("MP4")
    queue_view.quality_menu.set("Best Available")
    queue_view._sync_quality_state()
    app.add_links_from_text(MP4_URL)
    pump(app, 1.0)
    expect("two cards", len(app.cards) == 2, str(len(app.cards)))
    grab("10_app_int_queued")

    app.on_start_queue()
    grab("11_app_int_running")

    deadline = time.time() + 240
    while time.time() < deadline:
        pump(app, 0.3)
        counts = app.queue_manager.counts()
        if counts["completed"] == 2:
            break
    expect("both completed", counts["completed"] == 2, str(counts))
    grab("12_app_int_completed")

    # Verify files exist in the per-format subfolders
    downloads = _TMP / "downloads"
    mp3_files = list((downloads / "MP3").glob("*.mp3"))
    mp4_files = list((downloads / "MP4").glob("*.mp4"))
    expect("mp3 in MP3/", len(mp3_files) == 1, str(sorted(str(p.name) for p in downloads.rglob("*"))))
    expect("mp4 in MP4/", len(mp4_files) == 1,
           str(sorted(str(p.name) for p in downloads.rglob("*"))))

    # History view reflects the outcomes
    app.show_view("history")
    pump(app, 0.5)
    grab("13_app_int_history")
    expect("history rows", len(app._views["history"]._list.winfo_children()) >= 2)

    # Settings view versions populate from the real binaries
    app.show_view("settings")
    pump(app, 0.5)
    grab("14_app_int_settings")

    app._on_close(force=True)
    pump(app, 0.5)

    print()
    if failures:
        print(f"APP INTEGRATION FAILED: {failures}")
        return 1
    print("APP INTEGRATION PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
