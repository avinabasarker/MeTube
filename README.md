<div align="center">
  <img src="assets/icons/app_256.png" alt="MeTube icon" width="110">
  <h1>MeTube</h1>
  <p><strong>A clean desktop app that downloads YouTube links as MP3, M4A, or MP4.</strong></p>
  <p>
    <a href="https://github.com/avinabasarker/MeTube/releases/latest"><img src="https://img.shields.io/github/v/release/avinabasarker/MeTube?style=flat-square" alt="Latest release"></a>
    <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Android%20%7C%20Linux-informational?style=flat-square" alt="Platforms">
    <img src="https://img.shields.io/badge/license-MIT%20%2F%20GPL--3.0-informational?style=flat-square" alt="License">
  </p>
</div>

MeTube is a simple desktop app for saving YouTube videos and audio. Paste one or more links, choose a format, and let the queue do the rest. No accounts, no ads, and no telemetry — everything stays on your device.

## Download

Get the newest files from the [Releases page](https://github.com/avinabasarker/MeTube/releases/latest).

| Platform | File | Notes |
|---|---|---|
| Windows 10/11 (64-bit) | `MeTube.exe` | No installation. Just download and run. |
| Android 10 or newer | `MeTube-2.1.1-android.apk` | For arm64 and armeabi-v7a. About 125 MB. |
| Linux | Built from source | See [scripts](scripts) and the release notes. |

**Windows:** put `MeTube.exe` in a folder you can write to (Desktop, `D:\Apps`, or a USB stick — not Program Files) and double-click it. On the first run, Windows SmartScreen may say *"Windows protected your PC"*. Click **More info → Run anyway**. This is normal for unsigned apps.

**Android:** copy the APK to your phone and open it, or install it with:

```bash
adb install -r -t MeTube-2.1.1-android.apk
```

Android will warn that the app is from an unknown source and that it is a debug build. Allow it to continue.

## Features

- **Audio and video:** MP3 (320 kbps), M4A, and MP4 from 360p up to 2160p.
- **Smart queue:** paste many links at once. Each item has its own pause, resume, cancel, and retry.
- **Playlists:** paste a playlist link to add its videos. Playlists are capped at 200 items by default.
- **Clean downloads:** automatic cover art and tags for audio, duplicate skipping, and safe file names.
- **Reliable by design:** automatic retries, a stall watchdog, and keep-awake while a queue runs.
- **History and settings:** the last 100–200 downloads, your download folder, and more.
- **Self-updating engine:** MeTube keeps yt-dlp up to date for you.
- **Cookies support:** read cookies from your browser or a `cookies.txt` file for age-restricted and members-only videos.
- **Private:** no accounts, no analytics, and no uploads.

## Quick start

### Windows

1. Download `MeTube.exe` and put it in a writable folder.
2. Double-click `MeTube.exe`. The app fetches its engine files (yt-dlp, ffmpeg, ffprobe) on the first run.
3. Pick a download folder when asked. MeTube remembers it.

### Android

1. Install the APK.
2. Paste a YouTube link, pick MP3, M4A, or MP4, and press **Add to queue**.
3. Files are saved to `Download/` on your phone.

## First launch

A small window asks where your downloads should be saved. Pick a folder or press **Use default** (`Downloads\MeTube`), then click **Save and continue**. MeTube remembers the folder, so you will not see this window again unless you reset the settings.

The main window shows the current folder under the queue counter ("Saving to *folder*"). Click it to open the folder.

## Using MeTube

1. Paste links into the box at the bottom. Separate them with commas, new lines, or semicolons.
2. Pick a format (and a quality for MP4) at the top.
3. Click **Add to Queue** or press `Ctrl+Enter`.
4. Each card shows progress, speed, and the time left. The short countdown between downloads is a small delay that helps avoid bot checks.

A few things to know:

- A link like `youtube.com/watch?v=X&list=Y` downloads only the single video. Paste a playlist link (`playlist?list=…`) to add the whole playlist.
- The same video pasted twice is added only once, even in different link formats.
- Two different videos with the same title are renamed: `Song.mp3`, `Song (1).mp3`, and so on.
- The quality list is greyed out for MP3 and M4A, because quality only applies to MP4.
- Opening MeTube a second time brings the running window to the front.

## Where your data lives

MeTube keeps everything in one place, next to the exe:

```
MeTubeShip/
├─ MeTube.exe
├─ README.txt
├─ bin/                 yt-dlp.exe, ffmpeg.exe, ffprobe.exe
└─ data/                created on first run
   ├─ settings.json     your settings (folder, format, delays, …)
   ├─ queue.json        queue snapshot (can be restored after a crash)
   ├─ history.json      download history
   ├─ thumbs/           cached thumbnails
   └─ logs/             app.log and crash.log
```

If the folder is not writable (for example, Program Files), MeTube uses `%APPDATA%\MeTube\` instead and notes this in the log.

**Moving to another computer:** copy the whole folder. To start clean, delete the `data` folder before you copy.

## Cookies

Go to **Settings → Cookies**. There are two options:

- **Read cookies from this browser:** choose the browser you are signed in to YouTube with (Chrome, Edge, Firefox, Brave, …). Nothing is uploaded.
- **Use a cookies.txt file:** import a Netscape-format cookie file (for example from a "Get cookies.txt" extension). This option wins when both are set.

Cookies also unlock age-restricted videos. Leave both options empty to use MeTube without cookies. If yt-dlp says the cookie database is locked, close the browser first.

## Engine files

MeTube needs three files in the `bin` folder next to `MeTube.exe`:

```
MeTubeShip/
└─ bin/
   ├─ yt-dlp.exe     exact name, lowercase
   ├─ ffmpeg.exe     exact name
   └─ ffprobe.exe    exact name
```

The names matter. `yt-dlp (1).exe`, `FFMPEG.EXE`, or `yt-dlp.exe.txt` will not be found.

MeTube looks in `<MeTube.exe folder>\bin` first, then in the `bin` folder of its data folder. If the files are missing, it downloads them. The button shows "Preparing engine…" while it does.

Official sources:

- yt-dlp: `https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe`
- ffmpeg and ffprobe: `https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip` (copy `ffmpeg.exe` and `ffprobe.exe` out of the `bin` folder inside the zip)

## Troubleshooting

| Problem | What to do |
|---|---|
| **"Add to Queue" stays on "Preparing engine…"** | Put `yt-dlp.exe`, `ffmpeg.exe`, and `ffprobe.exe` in a `bin` folder next to `MeTube.exe`, then restart the app. |
| **"Sign in to confirm you're not a bot" or HTTP 429** | This is a YouTube bot check, often after many downloads. MeTube retries automatically. If it keeps happening, set up **Settings → Cookies**. |
| **Nothing downloads** | Check your internet connection, press **Retry**, then update the engine from **Settings**. |
| **HTTP Error 403** | A short YouTube hiccup. MeTube retries automatically. |
| **MP4 conversion fails** | `ffmpeg.exe` or `ffprobe.exe` is missing or damaged. Use **Settings → Re-download components**. |
| **Files go to the wrong folder** | Go to **Settings → Download folder**, pick a folder, and save. The change applies from the next item. |
| **Downloads go somewhere else after moving to a new PC** | The old folder is not on the new PC. MeTube switches to `MeTubeShip\downloads\` and tells you. Pick a new folder in Settings if you like. |
| **"Not enough free disk space"** | Free some space on the download drive (or in `%TEMP%`), then press **Retry**. |
| **The app closes at startup** | Open `data\logs\crash.log` to see the full error. |
| **The queue seems stuck** | Open `data\logs\app.log`. Each download logs its start, folder, and result. |
| **Quality list is greyed out** | This is normal. Quality only applies to MP4. |

Tip: **Settings → Open logs folder** takes you straight to the logs.

## Personal use

MeTube is a personal-use tool and does not include any content. Downloading material you do not have the right to download may break YouTube's Terms of Service or the rights of the copyright holder. Use it only for content you are allowed to save — your own uploads, public-domain material, Creative Commons material, or content the rights holder permits. You are responsible for how you use it.

MeTube has no accounts and no analytics. It sends only the requests needed to fetch the videos you ask for.

## License

| Component | License |
|---|---|
| MeTube (desktop) | MIT — see [LICENSE](LICENSE) |
| MeTube (Android APK) | GPL-3.0, because it links to youtubedl-android |
| yt-dlp | Unlicense (public domain) |
| FFmpeg / FFprobe | LGPL / GPL — see the FFmpeg project |
