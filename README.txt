================================================================================
 MeTube 2.0  (Linux)
 A dark, professional desktop app for downloading YouTube links as MP3,
 M4A or MP4 - with a queue, parallel downloads, history and auto-updating
 engine. Runs on Linux x86_64 (and on Windows from the same source tree).
================================================================================

QUICK START
-----------
1. Keep this folder together (the MeTube executable and the assets folder).
2. Start it:
     ./MeTube            (the standalone build - no Python needed)
   or from the source tree:
     ./run.sh            (creates a venv and installs dependencies)
3. The first launch downloads the engine (yt-dlp + ffmpeg, ~100 MB, one
   time). Watch the "Add to Queue" button - it shows progress while
   "Preparing engine..." and turns active when everything is verified.
4. A small window asks where downloads should be saved. Pick a folder (the
   default is ~/Downloads/MeTube) and press "Save and continue".
5. Paste YouTube links (commas, newlines or semicolons), pick a format chip
   or dropdown, press "Add to Queue" - then press "Start".

Desktop menu entry:
     ./install-desktop.sh               add "MeTube" to your app menu
     ./install-desktop.sh --uninstall   remove it again

WHAT IT DOES
------------
  - Formats: MP3 (320K), M4A, MP4 (Best Available / 360p / 480p / 720p /
    1080p / 1440p / 2160p). Quality falls back to the nearest lower tier
    instead of failing.
  - Audio files get embedded cover art and metadata.
  - Bulk paste, drag & drop links onto the window, playlist expansion,
    duplicate skipping, download archive (skip already-downloaded videos).
  - Parallel downloads (1-4 at once, anti-bot delays kept between starts).
  - Queue reorder: drag queued cards with the grip dots on their left edge.
  - Manual start: items wait in the queue until you press "Start"
    (switchable to fully automatic in Settings).
  - Subtitles can be embedded into MP4 (Settings -> Features).
  - Browser cookies for age-restricted / members-only videos
    (Firefox, Chrome, Chromium, Brave, Edge, Vivaldi, LibreWolf, Opera).
  - Auto-update yt-dlp: a silent daily check downloads and verifies the new
    build in the background. "Check for updates now" is always available.
  - Desktop notification + soft chime when the queue finishes.
  - System tray icon (Show/Hide, Pause/Resume, Quit). On GNOME you may need
    the "AppIndicator" extension for tray icons.
  - The window remembers its size and position; the sidebar remembers its
    collapse state. History keeps the last 100 downloads.
  - No accounts, no telemetry, no uploads - everything stays on your PC.

WHERE YOUR DATA LIVES
---------------------
Everything MeTube remembers sits in ./data (next to the executable):

  data/settings.json    your settings
  data/queue.json       queue snapshot (offers a restore after a crash)
  data/history.json     last 100 download outcomes
  data/archive.txt      downloaded video IDs (when the archive is enabled)
  data/thumbs/          cached thumbnails
  data/logs/app.log     rolling application log
  data/logs/crash.log   written only if the app ever hits an unhandled error
  data/bin/             engine files (auto-downloaded on first run)

If ./data cannot be created (read-only folder), MeTube falls back to
~/.local/share/MeTube/ and says so in the log.

TROUBLESHOOTING
---------------
| "Add to Queue" says "Preparing engine..." | Let it finish (~100 MB once). |
| Bot check / HTTP 429                      | MeTube retries with other YouTube clients (5s, then 60/120/240s cooldowns). Still failing? Wait and press Retry. |
| Nothing downloads                         | Check your internet, then Settings -> Engine & Updates -> "Check for updates now". |
| MP4 conversion fails                      | Settings -> Engine & Updates -> "Re-download engine". |
| Downloads land in the wrong folder        | Settings -> Downloads -> change folder (applies from the next item). |
| No finish notification                    | GNOME needs the AppIndicator extension for tray + notifications; the in-app toast always works. |
| The app looks stuck                       | Open data/logs/app.log - every download logs its start, folder and outcome. |
| Second launch does nothing new            | MeTube is single-instance: the running window is brought to the front. |

Manual engine install: create a folder named "bin" next to the MeTube
executable and place exactly these files inside:
  bin/yt-dlp      from https://github.com/yt-dlp/yt-dlp/releases
  bin/ffmpeg      from https://github.com/yt-dlp/FFmpeg-Builds/releases
  bin/ffprobe     (same archive as ffmpeg)
MeTube checks ./bin first, then data/bin, then downloads by itself.

PERSONAL USE
------------
MeTube is a personal-use tool and does not include any content. Downloading
material you do not have the right to download may violate YouTube's Terms
of Service and/or the rights of the copyright holder. Use it for content you
are allowed to save. MeTube has no accounts, no analytics and sends nothing
but the requests required to fetch the videos you ask for.

Engine components: yt-dlp (Unlicense), FFmpeg/FFprobe (LGPL/GPL).
MeTube itself: MIT.
================================================================================
