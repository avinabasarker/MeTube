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

Work in progress. One link at a time works. The queue, the foreground service,
settings, history and the share sheet are not built yet.
