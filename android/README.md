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

Run once on a phone: a GFY-LX2P with Android 14, debug APK installed with
`adb install`. What worked there:

- An MP3 download and an MP4 download of a short video, both written to
  `Download/` with the right name and type. The "1080p MP4" preset worked, so
  the FFmpeg merge ran.
- The share sheet: a link shared from another app joined the queue and started
  with the format and quality picked last on the queue screen (MP3 / Best
  Available until you change it).
- History showed the finished file name; the settings screen kept "3 at a
  time" after a restart.
- A bad link failed with yt-dlp's own reason on the card.
- A video that needs a sign-in or is age-restricted gets a short card instead:
  "This video is age-restricted. Tap Settings, Import cookies.txt, and use a
  cookies.txt from an account that can watch it." History keeps the full
  yt-dlp line.
- The notification read "MeTube - 1 downloading, 0 queued" during a download.
  Android puts it under the silent notifications, so the shade must be
  expanded to see the progress line.

Cookies: a real cookie file from a signed-in browser was imported on the phone
and used by yt-dlp, but the account behind it is not age-verified, so an
age-restricted video still did not download. See **Cookies** below for the
steps and the exact messages.

Pause, Resume and Cancel were tried on a 10 minute video (1080p MP4, 313 MB):

- Pause stopped yt-dlp (no `libpython` process was left), the card said
  "Paused", and the part file was deleted, so Resume starts that item again
  from the beginning.
- Resume ran the same item again to the end: "Completed ✓" and the file in
  `Download/`.
- Cancel stopped it, and left no file in `Download/` and no failure in
  History.
- Pause on a queued item (1 download at a time): the second link showed
  "Queued". Pause turned it to "Paused" and yt-dlp never started for it,
  while the first download kept going. Resume from that card then ran it.
- Pause all with two downloads running (2 at a time): both cards turned to
  "Paused", both yt-dlp processes stopped, and the app's cache stopped
  growing. Start ran both again.
- Screen off: with the phone asleep for the whole run the app's cache grew
  from 12 MB to 306 MB and the finished file appeared in `Download/`, so the
  screen going off does not stop a download.

The other controls were tried the same day:

- **M4A**: Me at the zoo downloaded as `Me at the zoo.m4a` (446,279 bytes).
- **Downloads at the same time**: with the setting at 1, two more links waited
  as "Queued" with one yt-dlp process. Setting it to 3 on the Settings screen
  started both at once (three processes, three work folders) with no restart.
- **History → Clear** emptied the list and showed "Nothing here yet. Each
  finished download shows up with its file name." New downloads then filled it
  again.
- **Remove** took the last finished card out of the queue (29 rows to 28).
- The notification line followed the run: "MeTube - 3 downloading, 0 queued"
  with three downloads going.

Not tried yet: Android 10 to 13, the **Remove** button for cookies (it would
delete the imported login), and a private or age-restricted video that really
downloads.

A 10 minute video failed with "HTTP Error 403: Forbidden" while a short one
worked. After Settings → "Update now" replaced the yt-dlp file (3 MB, 16:07)
the same video downloaded: a 313 MB MP4 at 1080p in `Download/`.

## yt-dlp and FFmpeg updates

- **yt-dlp updates itself.** The app looks for a new stable yt-dlp once a week
  when it starts, and Settings has an **Update now** button. This is the part
  that breaks when YouTube changes, so an old yt-dlp is the usual cause of a
  link that stops working.
- The library asks the GitHub API first. Some mobile networks answer that call
  with nothing useful (it failed on the test phone), so the app then downloads
  the release file from
  `https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp` and puts it
  in place of the old one. The Settings line under "yt-dlp" then shows what
  runs: the library's version, the time this app replaced the file, or else the
  size and date of that file.
- **FFmpeg cannot update at runtime.** The bundled library has no update call
  for it, so FFmpeg only changes with a new APK. yt-dlp needs FFmpeg only for
  MP3 / M4A conversion and for the MP4 merge.

## Cookies

Settings → **Import cookies.txt** takes a `cookies.txt` exported from a browser
and keeps it in the app's own folder. Every download then passes it to yt-dlp,
which unlocks private, members-only and age-restricted links and helps with
"sign in to confirm you're not a bot". The file is not uploaded anywhere.
**Remove** deletes it.

What was tried on the phone (Android 14, 10 Dec 2026):

1. A cookies.txt exported from a browser where the account is signed in was
   imported with the phone's file picker. Settings said "cookies.txt is in
   use" and the app's copy was 56,765 bytes.
2. That file is a real login: on a computer the same file listed the account's
   Liked videos, which YouTube shows only to a signed-in user.
3. Age-restricted video `https://youtu.be/NV6m8jmJr4I`:
   - without cookies the app said
     "Sign in to confirm your age. This video may be inappropriate for some
     users. Use --cookies for the authentication".
   - with the cookies in place the same app said
     "Sorry, this content is age-restricted".
   So the cookies do reach YouTube from the app, and YouTube treats the request
   as signed in. The account itself is not age-verified, so this video still
   does not download.
4. A normal video with the cookies in place downloaded as before: Me at the zoo
   (1).mp3, 787,656 bytes.

Still not shown: a private or age-restricted video that really downloads. That
needs an account YouTube lets watch such a video, plus the link for a private
one.

Not built yet: playlist expansion, and embedded subtitles (the desktop app has
those; the phone has no setting for them).
