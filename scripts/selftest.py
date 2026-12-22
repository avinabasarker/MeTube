"""MeTube 2.0 selftest - logic-level checks, no GUI required.

    python3 scripts/selftest.py

Exercises: filename sanitising, URL parsing, model round-trips, settings,
store persistence + history cap, archive, engine claim/parallel/reorder
logic, speed parsing, updater version comparison and tag extraction.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Isolate the data dir for the whole run.
_TMP = Path(tempfile.mkdtemp(prefix="metube_selftest_"))
os.environ["METUBE_DATA_DIR"] = str(_TMP)

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASS.append(name)
    else:
        FAIL.append(f"{name}  {detail}")
        print(f"FAIL: {name} {detail}")


# --------------------------------------------------------------------------
import metube.binaries as binaries  # noqa: E402
import metube.config as config  # noqa: E402
import metube.downloader as downloader  # noqa: E402
import metube.engine as engine  # noqa: E402
import metube.models as models  # noqa: E402
import metube.settings as settings  # noqa: E402
import metube.store as store  # noqa: E402
import metube.theme as theme  # noqa: E402
import metube.updater as updater  # noqa: E402
import metube.utils as utils  # noqa: E402


def test_utils() -> None:
    check("sanitize basic", utils.sanitize_filename("My: Video?") == "My Video")
    check("sanitize empty", utils.sanitize_filename("") == "video")
    check("sanitize trailing dots", utils.sanitize_filename("name...") == "name")
    check("sanitize long", len(utils.sanitize_filename("x" * 500)) == 100)
    check("video id watch", utils.extract_video_id(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ")
    check("video id youtu.be", utils.extract_video_id(
        "https://youtu.be/dQw4w9WgXcQ?t=1") == "dQw4w9WgXcQ")
    check("video id shorts", utils.extract_video_id(
        "https://www.youtube.com/shorts/abc12345678") == "abc12345678")
    check("video id none", utils.extract_video_id("https://example.com") is None)
    check("playlist url", utils.is_playlist_url(
        "https://www.youtube.com/playlist?list=PL123"))
    check("not playlist when v present", not utils.is_playlist_url(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL123"))
    check("split links", utils.split_links("a, b\nc; d") == ["a", "b", "c", "d"])
    check("canonical url", utils.canonical_url("abc") ==
          "https://www.youtube.com/watch?v=abc")
    check("speed MiB", abs(utils.speed_to_bytes_per_second("2.35MiB/s") - 2.35 * 1024**2) < 1)
    check("speed KiB", abs(utils.speed_to_bytes_per_second("912.5KiB/s") - 912.5 * 1024) < 1)
    check("speed unknown", utils.speed_to_bytes_per_second("~0") == 0.0)
    check("speed blank", utils.speed_to_bytes_per_second("") == 0.0)
    check("human speed", utils.humanize_speed(2.35 * 1024**2) == "2.35 MiB/s")


def test_models() -> None:
    item = models.QueueItem(url="https://www.youtube.com/watch?v=abc")
    check("item id generated", len(item.id) == 12)
    check("item status default", item.status == models.STATUS_QUEUED)
    data = item.to_dict()
    clone = models.QueueItem.from_dict(data)
    check("item round trip", clone.id == item.id and clone.url == item.url)
    check("is_terminal failed", models.is_terminal("Failed: whatever"))
    check("is_terminal queued", not models.is_terminal(models.STATUS_QUEUED))
    check("meta line", "Audio 320K" in models.QueueItem(
        url="u", fmt="MP3").meta_line)


def test_settings() -> None:
    s = settings.Settings()
    check("default parallel 1", s.parallel_downloads == 1)
    check("default manual", s.queue_mode == "manual")
    check("langs clean", s.subtitle_langs == "en")
    s["parallel_downloads"] = 9
    check("parallel clamped", s.parallel_downloads == 4)
    s["subtitle_langs"] = "EN, hi ;FR"
    check("langs normalised", s.subtitle_langs == "en,hi,fr")
    check("delays defaults", s.validated_delays() == (3, 5))
    s["delay_min"] = 0
    s["delay_max"] = 1
    check("delays clamp", s.validated_delays() == (2, 2))

    settings.save_settings(s)
    loaded = settings.load_settings()
    check("settings persisted", loaded.parallel_downloads == 4)
    settings.reset_for_first_run()
    check("settings reset", not settings.settings_exist())


def test_store() -> None:
    item = models.QueueItem(url="u1", video_id="vid00000001", title="T")
    store.save_queue([item])
    loaded = store.load_queue()
    check("queue persisted", len(loaded) == 1 and loaded[0].video_id == "vid00000001")
    store.append_history(item, status=models.STATUS_COMPLETED, file_path="/x.mp3")
    rows = store.load_history()
    check("history row", rows and rows[0]["title"] == "T")
    for i in range(120):
        store.append_history(item, status="Completed ✓")
    rows = store.load_history()
    check("history capped at 100", len(rows) == 100)
    store.clear_history()
    check("history cleared", store.load_history() == [])
    store.archive_add("vid00000002")
    store.archive_add("vid00000001")
    store.archive_add("vid00000002")
    check("archive has", store.archive_has("vid00000002"))
    check("archive dedupe", len(store.load_archive()) == 2)
    store.clear_archive()
    check("archive cleared", not store.archive_has("vid00000002"))


def test_engine_logic() -> None:
    """Claim, parallel cap and reorder logic without real downloads."""
    events: "list[dict]" = []
    import queue as q

    event_queue = q.Queue()
    app_settings = settings.Settings()
    manager = engine.QueueManager(event_queue, lambda: app_settings)
    a = models.QueueItem(url="u", video_id="aaa", title="A")
    b = models.QueueItem(url="u2", video_id="bbb", title="B")
    c = models.QueueItem(url="u3", video_id="ccc", title="C")
    for item in (a, b, c):
        manager.add_item(item)

    claimed = manager._claim_next()
    check("claim first queued", claimed is not None and claimed.id == a.id)
    check("claim sets starting", claimed.status == models.STATUS_STARTING)
    second = manager._claim_next()
    check("claim honours parallel=1", second is None)
    app_settings["parallel_downloads"] = 3
    manager.refresh_settings()
    second = manager._claim_next()
    third = manager._claim_next()
    check("parallel claims", second is not None and third is not None)
    check("fourth claim blocked", manager._claim_next() is None)

    manager.reorder_queue([c.id, a.id, b.id])
    order = [item.id for item in manager.snapshot()]
    check("reorder", order == [c.id, a.id, b.id])

    # aggregate speed bookkeeping
    with manager._lock:
        manager._active_speeds = {a.id: 1024.0, b.id: 2048.0}
    check("aggregate speed", manager.aggregate_speed() == 3072.0)

    # counts
    counts = manager.counts()
    check("counts active", counts["active"] == 3)
    check("counts pending", counts["pending"] == 0)


def test_restore_autoretry() -> None:
    """Auto-retry must put failed items back in the queue at launch.

    Failed items are terminal for ``_is_done()``, so the requeue has to happen
    before the pending list is built.  ``_maybe_restore`` needs only three
    attributes, so a plain stub drives it - no Tk root, no App instance.
    """
    import app as app_module

    class _Queue:
        def __init__(self) -> None:
            self.items: list = []

        def add_item(self, item) -> None:
            self.items.append(item)

    class _Stub:
        def __init__(self, auto_retry: bool) -> None:
            self.settings = settings.Settings()
            self.settings["auto_retry_on_launch"] = auto_retry
            self.queue_manager = _Queue()

        def wait_window(self, _dialog) -> None:
            pass

    class _FakeDialog:
        last: tuple | None = None

        def __init__(self, master, pending: int, retried: int = 0) -> None:
            self.result = True
            _FakeDialog.last = (pending, retried)

    original_dialog = app_module.RestoreSessionDialog
    app_module.RestoreSessionDialog = _FakeDialog
    try:
        store.save_queue([
            models.QueueItem(url="u1", title="bad",
                             status="Failed: Video unavailable",
                             failure_reason="Video unavailable"),
            models.QueueItem(url="u2", title="wait"),
        ])

        stub = _Stub(True)
        app_module.App._maybe_restore(stub)
        restored = {item.title: item for item in stub.queue_manager.items}
        bad = restored.get("bad")
        check(
            "auto-retry requeues failed items",
            bad is not None and bad.status == models.STATUS_QUEUED,
            "not restored" if bad is None else bad.status,
        )
        check(
            "auto-retry clears the failure reason",
            bad is not None and bad.failure_reason == "",
            "not restored" if bad is None else bad.failure_reason,
        )
        check(
            "auto-retry is reported to the dialog",
            _FakeDialog.last == (2, 1),
            str(_FakeDialog.last),
        )

        store.save_queue([
            models.QueueItem(url="u1", title="bad",
                             status="Failed: Video unavailable",
                             failure_reason="Video unavailable"),
        ])
        stub_off = _Stub(False)
        app_module.App._maybe_restore(stub_off)
        item_off = stub_off.queue_manager.items[0] if stub_off.queue_manager.items else None
        check(
            "auto-retry off leaves the item failed",
            item_off is not None and item_off.status.startswith("Failed"),
            "not restored" if item_off is None else item_off.status,
        )
    finally:
        app_module.RestoreSessionDialog = original_dialog
        store.clear_queue()


def test_js_runtime_policy() -> None:
    """The ~100 MB runtime is asked about once and never re-tried blindly."""
    import app as app_module

    cases = (
        (False, False, "unset", app_module.JS_RUNTIME_SKIP),
        (True, True, "unset", app_module.JS_RUNTIME_SKIP),
        (True, False, "unset", app_module.JS_RUNTIME_ASK),
        (True, False, "accepted", app_module.JS_RUNTIME_DOWNLOAD),
        (True, False, "declined", app_module.JS_RUNTIME_SKIP),
        (True, False, "failed", app_module.JS_RUNTIME_SKIP),
    )
    for cookies_on, installed, state, expected in cases:
        actual = app_module.js_runtime_action(cookies_on, installed, state)
        check(
            f"js runtime action cookies={cookies_on} installed={installed} {state}",
            actual == expected,
            actual,
        )


def test_downloader_command() -> None:
    # Command construction must not require a real binary: point the resolver
    # at a dummy path (the real engine is exercised by the pipeline test).
    import unittest.mock

    fake = Path(_TMP) / "bin" / "yt-dlp"
    fake.parent.mkdir(parents=True, exist_ok=True)
    fake.write_text("", encoding="utf-8")
    fake.chmod(0o755)

    with unittest.mock.patch.object(
        downloader.binaries, "resolve_binary", return_value=fake
    ):
        item = models.QueueItem(url="https://www.youtube.com/watch?v=abc", fmt="MP4",
                                quality="720p", title="Test Video")
        argv, base = downloader.build_command(
            item, Path(_TMP) / "dl", settings={"subtitles_enabled": True,
                                               "subtitle_langs": "en,hi",
                                               "cookies_browser": "None"})
        joined = " ".join(argv)
        check("mp4 height filter", "bestvideo*[height<=720]" in joined)
        check("embed subs", "--embed-subs" in joined)
        check("sub langs", "en,hi" in joined)
        check("no cookies", "--cookies-from-browser" not in joined)
        check("url last", argv[-1] == item.url)
        check("base title", base == "Test Video")

        argv2, _ = downloader.build_command(
            item, Path(_TMP) / "dl",
            settings={"subtitles_enabled": False, "cookies_browser": "firefox"})
        joined2 = " ".join(argv2)
        check("no subs when disabled", "--embed-subs" not in joined2)
        check("cookies added", "--cookies-from-browser firefox" in joined2)
        check("cookies before url", argv2.index("--cookies-from-browser") < len(argv2) - 1)

        item_mp3 = models.QueueItem(url="u", fmt="MP3", title="S")
        argv3, _ = downloader.build_command(item_mp3, Path(_TMP) / "dl", settings={})
        joined3 = " ".join(argv3)
        check("mp3 320k", "--audio-quality 320K" in joined3)
        check("mp3 embed thumb", "--embed-thumbnail" in joined3)

    # failure classification
    kind, _ = downloader.classify_failure(
        "ERROR: Sign in to confirm you're not a bot.")
    check("classify bot", kind == downloader.BOT)
    kind2, _ = downloader.classify_failure("ERROR: Video unavailable")
    check("classify permanent", kind2 == downloader.PERMANENT)
    kind3, _ = downloader.classify_failure("ERROR: connection reset by peer")
    check("classify transient", kind3 == downloader.TRANSIENT)

    # An unreadable browser profile is a configuration problem: retrying it
    # re-reads the same profile, so each case must be permanent and say why.
    cookie_cases = (
        ('ERROR: could not find chrome cookies database in "C:\\Users\\x"',
         "chrome"),
        ("ERROR: Failed to decrypt with DPAPI. See https://github.com/yt-dlp"
         "/yt-dlp/issues/10927 for more info", "decrypt"),
        ("ERROR: Could not copy Chrome cookie database.", "locked"),
    )
    for stderr_text, needle in cookie_cases:
        kind_c, reason_c = downloader.classify_failure(stderr_text)
        check(f"cookie error is permanent ({needle})",
              kind_c == downloader.PERMANENT, reason_c)
        check(f"cookie error names the cause ({needle})",
              needle in reason_c.lower(), reason_c)

    # A missing JavaScript runtime is only fatal for cookie sessions, and it
    # needs its own sentence instead of "no video formats found".
    challenge = (
        "WARNING: [youtube] abc: n challenge solving failed: Some formats may "
        "be missing.\nERROR: [youtube] abc: Requested format is not available."
    )
    kind_j, reason_j = downloader.classify_failure(challenge, browser="firefox")
    check("cookie challenge is permanent", kind_j == downloader.PERMANENT, reason_j)
    check("cookie challenge explains deno", "deno" in reason_j, reason_j)
    kind_n, reason_n = downloader.classify_failure(challenge)
    check("challenge message needs cookies", "deno" not in reason_n, reason_n)

    # Downloads run with --no-warnings, so this bare error is all the app ever
    # sees when the cookie session yields no formats.
    bare = (
        "ERROR: [youtube] abc: Requested format is not available. Use "
        "--list-formats for a list of available formats"
    )
    kind_e, reason_e = downloader.classify_failure(bare, browser="firefox")
    check("cookie format error is permanent", kind_e == downloader.PERMANENT, reason_e)
    check("cookie format error explains deno", "deno" in reason_e, reason_e)

    # yt-dlp's Brave/Edge errors both say "Chrome"; the configured browser wins.
    kind_b, reason_b = downloader.classify_failure(
        "ERROR: Could not copy Chrome cookie database.", browser="brave"
    )
    check("cookie error names the configured browser",
          "Brave" in reason_b and "Chrome" not in reason_b, reason_b)
    kind_o, reason_o = downloader.classify_failure(bare)
    check("format error without cookies keeps the engine's words",
          "deno" not in reason_o, reason_o)
    check("cookie failure points at Re-download engine",
          "Re-download engine" in reason_e, reason_e)

    # The JS runtime that cookie downloads need is only used when it exists.
    with unittest.mock.patch.object(binaries, "resolve_binary", return_value=None):
        with unittest.mock.patch.object(binaries.shutil, "which", return_value=None):
            check("no js runtime args without deno", binaries.js_runtime_args() == [])
            check("has_js_runtime is false without deno", not binaries.has_js_runtime())

        # A deno the user already has on PATH is used instead of downloading one.
        with unittest.mock.patch.object(
            binaries.shutil, "which", side_effect=lambda name: r"C:\tools\deno.exe"
            if name.lower().startswith("deno") else None,
        ):
            check("deno on PATH is detected", binaries.has_js_runtime())
            check("deno on PATH is passed to yt-dlp",
                  binaries.js_runtime_args()
                  == ["--js-runtimes", r"deno:C:\tools\deno.exe"])
    with unittest.mock.patch.object(
        binaries, "resolve_binary",
        side_effect=lambda name: Path(_TMP) / "bin" / name,
    ):
        fake_deno = Path(_TMP) / "bin" / binaries.DENO_NAME
        check("has_js_runtime sees the downloaded deno", binaries.has_js_runtime())
        check("js runtime args name the bundled deno",
              binaries.js_runtime_args()
              == ["--js-runtimes", f"deno:{fake_deno}"])
        argv_c, _ = downloader.build_command(
            models.QueueItem(url="u", fmt="MP4", quality="720p", title="S"),
            Path(_TMP) / "dl",
            settings={"cookies_browser": "firefox"},
        )
        joined_c = " ".join(argv_c)
        check("cookie command passes --js-runtimes",
              f"--js-runtimes deno:{fake_deno}" in joined_c, joined_c[-200:])
        check("js runtime flag precedes the url", argv_c[-1] == "u")

        argv_nocookie, _ = downloader.build_command(
            models.QueueItem(url="u", fmt="MP4", quality="720p", title="S"),
            Path(_TMP) / "dl", settings={"cookies_browser": "None"},
        )
        check("no runtime flag without cookies",
              "--js-runtimes" not in " ".join(argv_nocookie))
    check("outside cookies the cookie flag helper is empty",
          downloader.cookies_browser({"cookies_browser": "None"}) == ""
          and downloader.cookies_browser({}) == ""
          and downloader.cookies_browser({"cookies_browser": " Firefox "}) == "firefox")


def test_updater() -> None:
    check("tag from url", updater._tag_from_url(
        "https://github.com/yt-dlp/yt-dlp/releases/download/2025.01.26/yt-dlp_linux")
        == "2025.01.26")
    check("tag missing", updater._tag_from_url("https://github.com/x/y") is None)
    check("compare equal", updater._compare("2025.01.26", "2025.01.26") == 0)
    check("compare older", updater._compare("2025.01.26", "2025.02.01") == 1)
    check("compare newer", updater._compare("2025.03.01", "2025.02.01") == -1)


def test_theme() -> None:
    check("ember bg", theme.BG == "#101012")
    check("ember accent", theme.ACCENT == "#F59E0B")
    check("status color completed", theme.status_color("Completed ✓") == theme.SUCCESS)
    check("status color downloading",
          theme.status_color("Downloading… 1% · 1 MiB/s · ETA 00:10") == theme.ACCENT)
    check("edge color failed", theme.status_edge_color("Failed: x") == theme.FAILURE)
    theme.build_fonts("TestFamily")
    check("font rebuild", theme.FONT_BODY[0] == "TestFamily")
    theme.build_fonts("Inter")


def main() -> int:
    test_utils()
    test_models()
    test_settings()
    test_store()
    test_engine_logic()
    test_restore_autoretry()
    test_js_runtime_policy()
    test_downloader_command()
    test_updater()
    test_theme()

    print()
    print(f"selftest: {len(PASS)} passed, {len(FAIL)} failed")
    if FAIL:
        for name in FAIL:
            print(f"  - {name}")
        return 1
    print("ALL TESTS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
