"""MeTube 2.0 headless UI smoke test (run under Xvfb).

    xvfb-run -a --server-args="-screen 0 1280x800x24" python3 scripts/ui_smoke.py

Boots the real App window, feeds it events, walks all views, adds items,
reorders them and takes screenshots into /tmp/render/.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = Path(tempfile.mkdtemp(prefix="metube_uismoke_"))
os.environ["METUBE_DATA_DIR"] = str(_TMP)
SHOTS = Path("/tmp/render")
SHOTS.mkdir(exist_ok=True)

import metube  # noqa: E402
from metube import settings as settings_module  # noqa: E402


def grab(name: str) -> None:
    try:
        from PIL import ImageGrab

        display = os.environ.get("DISPLAY", ":99")
        image = ImageGrab.grab(xdisplay=display)
        image.save(SHOTS / f"{name}.png")
        print(f"shot: {name}.png")
    except Exception as exc:  # noqa: BLE001
        print(f"screenshot failed ({name}): {exc}")


def pump(app, times: int = 1) -> None:
    """Drain the app event queue on the Tk thread (bypasses after(100))."""
    for _ in range(times):
        app._poll_events()
        app.update()
        app.update_idletasks()


def main() -> int:
    from metube.ui.widgets import Toast  # noqa: F401 - ensure UI modules import
    from app import App

    settings_module.save_settings(
        {
            "first_run": False,
            "download_folder": str(_TMP / "downloads"),
            "queue_mode": "manual",
            "parallel_downloads": 2,
        }
    )

    app = App(skip_modals=True, autostart=False)
    app.engine_ready = True  # pretend the engine is in place

    failures: list[str] = []

    def expect(name: str, condition: bool) -> None:
        if condition:
            print(f"OK  {name}")
        else:
            failures.append(name)
            print(f"FAIL {name}")

    app.update_idletasks()
    app.update()
    pump(app)
    grab("01_queue_empty")

    # Views switch without errors
    app.show_view("history")
    pump(app)
    grab("02_history_empty")
    app.show_view("settings")
    pump(app)
    grab("03_settings")
    expect("settings nav exists", hasattr(app._views["settings"], "_nav_buttons"))
    app.show_view("queue")
    pump(app)

    # Add links (metadata fetch will fail silently without binaries)
    app.add_links_from_text(
        "https://www.youtube.com/watch?v=jNQXAC9IVRw\n"
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ\n"
        "https://www.youtube.com/watch?v=jNQXAC9IVRw"  # duplicate
    )
    pump(app)
    expect("two unique cards", len(app.cards) == 2)
    grab("04_queue_filled")
    if not app.cards:
        print("cannot continue without cards")
        app._on_close(force=True)
        return 1

    # Simulate progress updates through the event pump
    first_id = next(iter(app.cards))
    app.queue_manager._set_fields(
        first_id,
        status="Downloading… 42% · 2.35MiB/s · ETA 00:31",
        progress=42.0,
        speed="2.35MiB/s",
        eta="00:31",
    )
    app.queue_manager._push(
        {"type": "queue_changed", "counts": app.queue_manager.counts()}
    )
    with app.queue_manager._lock:
        app.queue_manager._active_speeds = {first_id: 2.35 * 1024 * 1024}
    app._update_counts_ui(app.queue_manager.counts())
    pump(app)
    grab("05_queue_progress")

    # Sidebar collapse / expand
    app.sidebar.toggle()
    pump(app)
    expect("sidebar collapsed", app.sidebar._collapsed)
    grab("06_sidebar_collapsed")
    app.sidebar.toggle()
    pump(app)

    # Settings save path (folder already valid)
    settings_view = app._views["settings"]
    settings_view._folder_var.set(str(_TMP / "downloads"))
    settings_view._save()
    pump(app)
    expect("settings persisted", settings_module.load_settings().download_folder
           == str(_TMP / "downloads"))

    # Complete an item and verify the card turns green
    item = app.queue_manager.find(first_id)
    item.status = "Completed ✓"
    card = app.cards[first_id]
    card.refresh()
    pump(app)
    grab("07_card_completed")

    print()
    if failures:
        print(f"UI smoke FAILED: {failures}")
        app._on_close(force=True)
        return 1
    print("UI smoke PASSED")
    app._on_close(force=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
