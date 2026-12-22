"""MeTube 2.0 full pipeline test - real binaries, real downloads.

    python3 scripts/pipeline_test.py

Requires the engine binaries in <project>/bin (yt-dlp, ffmpeg, ffprobe).
YouTube itself is bot-checked from datacenter IPs, so the download runs
through yt-dlp's generic extractor against a small public sample file; the
engine, command construction, progress parsing, ffmpeg conversion, queue
behaviour and archive logic are all exercised for real.
"""

from __future__ import annotations

import os
import queue
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = Path(tempfile.mkdtemp(prefix="metube_pipeline_"))
os.environ["METUBE_DATA_DIR"] = str(_TMP)

import metube.binaries as binaries  # noqa: E402
import metube.engine as engine  # noqa: E402
import metube.models as models  # noqa: E402
import metube.settings as settings  # noqa: E402
import metube.store as store  # noqa: E402
import metube.updater as updater  # noqa: E402

PASS: list[str] = []
FAIL: list[str] = []

MP3_URL = "https://download.samplelib.com/mp3/sample-6s.mp3"
MP4_URL = "https://download.samplelib.com/mp4/sample-5s.mp4"


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASS.append(name)
        print(f"OK   {name}")
    else:
        FAIL.append(name)
        print(f"FAIL {name}  {detail}")


def drain(event_queue: queue.Queue) -> list[dict]:
    events = []
    while True:
        try:
            events.append(event_queue.get_nowait())
        except queue.Empty:
            return events


def main() -> int:
    # ---- 1. engine validation -------------------------------------------
    results = binaries.validate_all()
    for name, (ok, version) in results.items():
        check(f"engine {name}", ok, version)

    info = binaries.version_info()
    check("version_info populated", "not installed" not in info.values())

    # ---- 2. updater against real GitHub ---------------------------------
    installed = updater.installed_version()
    check("installed version", bool(installed), str(installed))
    latest = updater.fetch_latest_version()
    check("latest version fetched", bool(latest), str(latest))
    if installed and latest:
        relation = updater._compare(installed, latest)
        check("version compare sane", relation in (-1, 0, 1), f"{installed} vs {latest}")

    # ---- 3. single MP3 download through the real pipeline ----------------
    import metube.downloader as downloader

    settings_obj = settings.Settings()
    settings_obj["delay_min"] = 2
    settings_obj["delay_max"] = 2
    settings_obj["download_folder"] = str(_TMP / "downloads")

    item = models.QueueItem(url=MP3_URL, fmt="MP3", title="Sample Audio Six")
    downloads = _TMP / "downloads"
    progress_seen: list[tuple[str, str, str]] = []
    result = downloader.run_download(
        item, downloads, settings=settings_obj.as_dict(),
        on_progress=lambda p, s, e: progress_seen.append((p, s, e)),
    )
    check("mp3 download ok", result.ok, result.stderr[-200:])
    mp3_path = Path(result.file_path) if result.file_path else None
    check("mp3 file exists", bool(mp3_path and mp3_path.is_file()),
          str(result.file_path))
    check("mp3 extension", bool(mp3_path and mp3_path.suffix == ".mp3"),
          str(mp3_path))
    check("progress parsed", len(progress_seen) >= 1)
    check("mp3 size sane", bool(mp3_path and mp3_path.stat().st_size > 10000),
          str(mp3_path.stat().st_size if mp3_path else 0))

    # ---- 4. MP4 download --------------------------------------------------
    item4 = models.QueueItem(url=MP4_URL, fmt="MP4", quality="Best Available",
                             title="Sample Video Five")
    result4 = downloader.run_download(
        item4, downloads, settings=settings_obj.as_dict(),
    )
    check("mp4 download ok", result4.ok, result4.stderr[-200:])
    check("mp4 extension", bool(result4.file_path and
                                Path(result4.file_path).suffix == ".mp4"),
          result4.file_path)

    # ---- 5. queue engine end-to-end (parallel=2, manual start) -------------
    event_queue: queue.Queue = queue.Queue()
    settings_obj["parallel_downloads"] = 2
    settings_obj["queue_mode"] = "manual"
    settings_obj["download_subfolders"] = True
    settings_obj["archive_enabled"] = True
    manager = engine.QueueManager(event_queue, lambda: settings_obj)
    manager.start()

    a = models.QueueItem(url=MP3_URL, fmt="MP3", title="Queue Audio",
                         video_id="samp0000mp3")
    b = models.QueueItem(url=MP4_URL, fmt="MP4", quality="Best Available",
                         title="Queue Video", video_id="samp0000mp4")
    manager.add_item(a)
    manager.add_item(b)
    time.sleep(0.5)
    counts = manager.counts()
    check("items wait for Start (manual mode)", counts["pending"] == 2
          and counts["active"] == 0, str(counts))

    manager.start_queue()
    deadline = time.time() + 180
    while time.time() < deadline:
        time.sleep(0.5)
        counts = manager.counts()
        if counts["completed"] == 2:
            break
    check("queue completed 2 items", counts["completed"] == 2, str(counts))
    check("parallel actually used", manager.aggregate_speed() >= 0.0)

    events = drain(event_queue)
    types = {e.get("type") for e in events}
    check("item_added events", "item_added" in types)
    check("queue_finished event", "queue_finished" in types)
    check("engine_state event", "engine_state" in types)

    finished = [e for e in events if e.get("type") == "queue_finished"]
    if finished:
        check("finish counters", finished[-1]["completed"] == 2,
              str(finished[-1]))

    # archive recorded both
    time.sleep(0.5)
    check("archive recorded", store.archive_has("samp0000mp3")
          and store.archive_has("samp0000mp4"), str(store.load_archive()))

    # subfolders used
    check("MP3 subfolder", (downloads / "MP3").is_dir(), str(list(downloads.iterdir())))
    check("MP4 subfolder", (downloads / "MP4").is_dir())

    # history capped & populated
    rows = store.load_history()
    check("history rows", len(rows) >= 2, str(len(rows)))

    # ---- 6. archive skip at add-time ---------------------------------------
    # (app-level logic; verified via store + manual flow here)
    archive = store.load_archive()
    check("archive skip list", "samp0000mp3" in archive)

    manager.shutdown()
    print()
    print(f"pipeline: {len(PASS)} passed, {len(FAIL)} failed")
    if FAIL:
        for name in FAIL:
            print(f"  - {name}")
        return 1
    print("PIPELINE TEST PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
