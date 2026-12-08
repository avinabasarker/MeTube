# MeTube for Android

The Android app for MeTube. It uses the same yt-dlp format and quality rules as
the desktop app.

## Licence

- The desktop app for Windows and Linux (everything outside this folder) is
  **MIT** — see `../LICENSE`.
- This Android app is **GPL-3.0** — see `LICENSE`. It links
  [youtubedl-android](https://github.com/yausername/youtubedl-android), which is
  GPL-3.0, so the whole app must be GPL-3.0 too.

## Requirements

- Android 10 or newer (API 29)
- JDK 17 and the Android SDK (platform 35, build-tools 35.0.0) to build

## Build

```bash
./gradlew assembleDebug
# app/build/outputs/apk/debug/app-debug.apk
```

The APK is large (about 125 MB) because it carries Python, yt-dlp and FFmpeg.

## State

Work in progress. The code builds and the APK was checked, but nothing has been
run on a phone or an emulator yet. Nobody has seen it download a file, show the
notification, or keep going with the screen off.

In the code, not yet tested: a queue, manual Start, Pause all, per-item pause /
resume / cancel / retry, and a foreground service. Finished files are written
to `Download/`.

Not built yet: a settings screen, history, playlist expansion, the share sheet,
`cookies.txt` import and the yt-dlp update. Parallel workers exist in the code
(1-4) but the setting is not on a screen yet, so it stays at 1.
