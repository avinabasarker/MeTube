# MeTube 2.1

A dark, professional desktop app for downloading YouTube links as **MP3 (320K) · M4A · MP4 (up to 2160p)** — with a proper queue, parallel downloads, history, and an engine that keeps itself up to date.

Cross-platform: **Linux** (primary) and **Windows**, from the same codebase. No accounts, no telemetry, no uploads — everything stays on your PC.

<img src="assets/icons/app_256.png" width="96" alt="MeTube icon">

---

## What's new in 2.1

MeTube 2.1 keeps the 2.0 feature set and fixes what got in the way:

- **Cookies that need a JavaScript runtime** — if the engine needs one to read cookies, MeTube asks once and can download Deno into its own data folder. Nothing to install by hand. Settings → Engine shows the version in use.
- **Cookie failures say why** — a browser profile that does not exist, or a locked cookie database, stops the item with one plain sentence instead of retrying forever.
- **Failed items come back on their own** — a retryable failure is queued again automatically; a permanent one keeps its message.
- **Cleaner exit** — closing the window cancels its own timers, so no Tcl errors land in the log on quit.

## What's new in 2.0

MeTube 2.0 is a full redesign and cross-platform port of the original Windows-only app.

- **New Ember UI** — near-black surfaces with a warm amber accent, collapsible sidebar, status-edge cards (the colored strip on each card tracks its state), compact icon actions with tooltips, quick-pick format chips, a designed empty state, drag & drop links onto the window, and a window that remembers its size and position. Bundled **Inter** font for identical rendering on Windows and Linux.
- **Linux support** — native engine binaries (`yt-dlp_linux`, static `ffmpeg`/`ffprobe`), XDG data folders, desktop notifications, single-instance wake-up, keep-awake via `systemd-inhibit`, "reveal in file manager" via freedesktop D-Bus.
- **Auto-updating engine** — a silent daily check downloads the newest yt-dlp, verifies it, and swaps it in atomically. A busy Windows binary is parked and applied on next launch.
- **Parallel downloads** — run 1–4 downloads at once (default 1). Anti-bot delays are kept between starts.
- **Manual start** — items wait in the queue until you press **Start** (switchable to fully automatic in Settings).
- **Queue reorder** — drag queued cards with the grip dots on their left edge.
- **Per-format subfolders** — `MP3/`, `M4A/`, `MP4/` inside your download folder (toggle).
- **Browser cookies** — age-restricted / members-only videos via Firefox, Chrome, Chromium, Brave, Edge, Vivaldi, LibreWolf or Opera.
- **Embedded subtitles** — soft subs inside MP4, no sidecar files (off by default, language list from a dropdown).
- **Download archive** — `data/archive.txt` remembers completed video IDs and silently skips them when pasted again.
- **Auto-retry failed items** on the next launch (optional).
- **Finish feedback** — desktop notification + a soft two-note chime when the queue drains.
- **System tray** — Show/Hide window, Pause/Resume queue, Quit.
- **History** capped at the last 100 downloads.

All the 1.x fundamentals are still here: per-card Pause/Resume/Cancel/Retry, bot-check client fallbacks with cooldown ladders, playlist expansion, duplicate skipping, queue restore after a crash, thumbnails, and disk-space guards.

---

## Quick start (Linux)

### Standalone build (no Python needed)

1. Build the folder once with `python3 scripts/build_ship.py` (it writes `dist/MeTube2.0-linux/`). This release publishes the Windows exe only.
2. Start it:

   ```bash
   ./MeTube
   ```

3. First launch downloads the engine (yt-dlp + ffmpeg, ~100 MB, one time). The **Add to Queue** button shows progress while it says *Preparing engine…* and activates once everything is verified.
4. A small window asks where downloads should be saved (default `~/Downloads/MeTube`), then you're done.

Optional — add MeTube to your application menu:

```bash
./install-desktop.sh               # adds the menu entry with the icon
./install-desktop.sh --uninstall   # removes it again
```

### Run from source

```bash
./run.sh
```

`run.sh` creates a virtualenv, installs the dependencies (needs `python3-tk` on Debian/Ubuntu: `sudo apt install python3 python3-venv python3-tk`), and starts the app.

### Windows

Download `MeTube.exe` from the [Releases page](../../releases/latest) and put it in a folder you can write to (Desktop, `D:\Apps` — not Program Files). Double-click it: the first launch asks once for a download folder, and the app fetches the engine (~230 MB) into its own data folder.

Or run `run.bat` from the source tree (needs Python 3.10+ from [python.org](https://python.org) with *Add to PATH*), or build the standalone exe with `python scripts/build_ship_win.py` (PyInstaller, produces `dist\MeTube2.0-win\`).

---

## How to use

1. **Paste links** into the box at the bottom — commas, newlines or semicolons, any mix. Drag & drop links from your browser onto the window also works.
2. **Pick a format** — the quick chips (`MP3 Music`, `1080p MP4`, `Best MP4`) or the two dropdowns.
3. **Add to Queue** (or `Ctrl+Enter`). Playlists expand automatically; a link like `watch?v=X&list=Y` adds only that video; duplicates are skipped silently; with the archive enabled, already-downloaded videos are skipped too.
4. **Press Start** (in manual mode). Each card shows progress, speed and ETA; the header shows aggregate stats for the whole queue.
5. Completed cards get **Show in folder** / **Open file** — or just double-click the card. Right-click any card for all actions.

Good to know:

- A **failed item never blocks the queue** — the rest continues, and Retry brings it back.
- The countdown between downloads is the **anti-bot delay**, not a freeze. On a bot check, MeTube retries with different YouTube clients (5 s), then cools down (60 s / 120 s / 240 s) automatically.
- Two different videos with the same title are auto-renamed: `Song.mp3`, `Song (1).mp3`, …
- The quality dropdown is greyed out for MP3/M4A — quality only applies to MP4.
- Keep-awake holds an idle/sleep inhibitor while a queue runs, so overnight downloads survive.
- Launching a second instance just brings the running window to the front.
- On GNOME, tray icons need the *AppIndicator* extension; the in-app toast and notification still work everywhere.

---

## Where your data lives

Everything sits in `data/` next to the executable (falls back to `%APPDATA%\MeTube` on Windows / `~/.local/share/MeTube` on Linux when the folder is read-only):

```
MeTube/
├─ MeTube               the executable (or app.py when running from source)
├─ data/                created on first run
│  ├─ settings.json     your settings
│  ├─ queue.json        queue snapshot (offers a restore after a crash)
│  ├─ history.json      last 100 download outcomes
│  ├─ archive.txt       downloaded video IDs (when archive is enabled)
│  ├─ thumbs/           cached thumbnails
│  ├─ logs/app.log      rolling log
│  ├─ logs/crash.log    written only on unhandled errors
│  └─ bin/              engine files (auto-downloaded on first run)
└─ install-desktop.sh   menu entry installer
```

### Manual engine install

MeTube looks for the engine in `<exe folder>/bin` first, then `data/bin`, then downloads it itself. To install manually, create `bin/` next to the executable with exactly these names:

| File | Source |
|---|---|
| `yt-dlp` (or `yt-dlp.exe` on Windows) | `https://github.com/yt-dlp/yt-dlp/releases/latest` |
| `ffmpeg` / `ffprobe` | `https://github.com/yt-dlp/FFmpeg-Builds/releases` (linux64 / win64 gpl builds) |

On Linux, make sure the files are executable (`chmod +x`). Wrong names (`yt-dlp (1)`, `FFMPEG.EXE`, `yt-dlp.txt`) will not be found.

---

## Troubleshooting

| Symptom | What to do |
|---|---|
| **"Preparing engine…" for a long time** | First run downloads ~100 MB. If it fails, check your internet; or drop the three files into `bin/` yourself (table above). |
| **"Sign in to confirm you're not a bot" / HTTP 429** | YouTube's bot check. MeTube switches clients and cools down automatically; for persistent cases enable **Settings → Features → Browser cookies** (works while your browser is closed for Firefox). |
| **Nothing downloads at all** | Settings → Engine & Updates → **Check for updates now**. Old yt-dlp builds are the #1 cause. |
| **MP4 conversion fails** | Settings → Engine & Updates → **Re-download engine**. |
| **Files land in the wrong folder** | Settings → Downloads → change the folder. Applies from the next item, no restart. |
| **"Not enough free disk space"** | Free space and press Retry — MeTube checks before starting, so nothing half-downloads. |
| **App vanished on startup** | Open `data/logs/crash.log` — it contains the full traceback. |
| **Queue looks stuck** | Open `data/logs/app.log` — every download logs its start, folder and outcome. |
| **Quality dropdown greyed out** | Deliberate — quality only applies to MP4. |
| **Second launch does nothing new** | Single-instance by design; the running window comes to the front. |

---

## Cookies (persistent bot checks)

Settings → Features → **Browser cookies** reads the cookie store of the browser you are signed in to YouTube with (Firefox, Chrome, Chromium, Brave, Edge, Vivaldi, LibreWolf, Opera). Nothing is uploaded, and the cookies also unlock age-restricted and members-only videos. Close the browser first if the engine reports a locked cookie database.

Reading cookies needs a small JavaScript runtime. If your PC has none, MeTube asks once and can download Deno into its own data folder (about 40 MB); the version in use is shown in Settings → Engine.

---

## Building from source

```bash
python3 -m pip install -r requirements-build.txt
python3 scripts/make_assets.py          # regenerate icons (already provided)
python3 scripts/build_ship.py           # Linux  -> dist/MeTube2.0-linux/
python3 scripts/build_ship_win.py       # Windows -> dist\MeTube2.0-win\
```

## Tests

```bash
python3 scripts/selftest.py             # 107 logic checks, no GUI
python3 scripts/pipeline_test.py        # real engine: downloads, queue, archive
xvfb-run python3 scripts/ui_smoke.py    # headless UI test + screenshots
xvfb-run python3 scripts/app_integration_test.py   # full app, real engine
```

## Project layout

```
app.py                  entry point: window, views, event pump, tray, drag&drop
metube/
├─ config.py            path resolution (portable data dir, XDG / APPDATA)
├─ binaries.py          engine resolution, validation, bootstrap download
├─ updater.py           daily yt-dlp auto-update (atomic, validated)
├─ downloader.py        yt-dlp command building, execution, failure parsing
├─ engine.py            parallel queue workers, manual start, reorder
├─ metadata.py          throttled title/thumbnail fetcher
├─ models.py            QueueItem + status vocabulary
├─ settings.py          settings defaults + persistence
├─ store.py             queue / history (cap 100) / archive persistence
├─ theme.py             Ember palette + fonts + icon tinting
├─ fonts.py             bundled Inter installation (GDI / fontconfig)
├─ keepawake.py         sleep inhibitor (Windows API / systemd-inhibit)
├─ notify.py            desktop notification (winotify / notify-send)
├─ sound.py             synthesised finish chime
├─ single_instance.py   named mutex (Win) / flock + unix socket (POSIX)
├─ logger.py            rotating log + crash log + error dialog
└─ ui/                  sidebar, cards, views, widgets, dialogs
scripts/                asset generation, builds, tests
assets/                 icons (app, tray, UI glyphs) + Inter fonts
```

---

## Personal use

MeTube is a personal-use tool and does not include any content. Downloading material you do not have the right to download may violate YouTube's Terms of Service and/or the rights of the copyright holder. Use it for content you are allowed to save — your own uploads, public-domain material, Creative Commons material, or wherever the rights holder permits it. You are responsible for how you use it.

MeTube has no accounts, no analytics, and sends nothing but the requests required to fetch the videos you ask for.

| Component | Licence |
|---|---|
| yt-dlp | Unlicense (public domain) |
| FFmpeg / FFprobe | LGPL / GPL — see the FFmpeg project |
| MeTube for Windows and Linux (this repository) | MIT — see `LICENSE` |
| MeTube for Android (`android/`) | GPL-3.0 — see `android/LICENSE` |
| youtubedl-android (used by the Android app) | GPL-3.0 |

## Licence

The desktop app for Windows and Linux is **MIT**. You can use it, change it and
share it, as long as you keep the copyright notice. See `LICENSE`.

The Android app in `android/` is **GPL-3.0**. It links
[youtubedl-android](https://github.com/yausername/youtubedl-android), which is
GPL-3.0, so the whole Android app must be GPL-3.0 too. See `android/LICENSE`.
