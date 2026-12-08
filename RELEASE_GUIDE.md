# How to publish MeTube 2.0 on GitHub Releases

This guide takes you from "code is ready" to a published release page your users can download from. Two routes: the **easy way** (browser only) and the **fast way** (GitHub CLI / git commands).

---

## 0. One-time preparation

### 0.1 Make sure the repo knows the new files

Push the new source to GitHub first (Releases attach files, but your repo should contain the matching source):

```bash
cd /path/to/MeTube          # your clone of avinabasarker/MeTube
git add -A
git commit -m "MeTube 2.0: cross-platform (Linux + Windows), Ember UI redesign, auto-updating engine"
git push origin main        # or "master" - check your default branch
```

### 0.2 Build the release artifacts

On your **Linux** machine (or the machine where you built this package):

```bash
python3 -m pip install -r requirements-build.txt
python3 scripts/build_ship.py
# -> dist/MeTube2.0-linux/
```

Zip the shipped folder (important: zip the FOLDER, so extracting gives one clean directory):

```bash
cd dist
zip -r MeTube-2.0-linux.zip MeTube2.0-linux
```

On a **Windows** machine (PyInstaller cannot cross-compile - the Windows exe must be built on Windows):

```bat
python -m pip install -r requirements-build.txt
python scripts\build_ship_win.py
cd dist
tar -a -c -f MeTube-2.0-win.zip MeTube2.0-win
```

> Tip: GitHub Actions can build the Windows artifact automatically for you. Ask me if you want a workflow file that builds both OS artifacts on every release.

---

## 1. Tag the release

Releases are attached to a git tag. Use semantic-ish naming that matches the app version:

```bash
git tag -a v2.0.0 -m "MeTube 2.0 - cross-platform release"
git push origin v2.0.0
```

---

## 2. Easy way - publish in the browser

1. Open your repo → **Releases** (right sidebar) → **Draft a new release**.
   Direct URL: `https://github.com/avinabasarker/MeTube/releases/new`
2. **Choose a tag** → type `v2.0.0` → pick the tag you just pushed (or "Create new tag from main" if you skipped step 1).
3. **Release title:** `MeTube 2.0`
4. **Describe this release** - paste something like:

   ```markdown
   MeTube 2.0 - the cross-platform release.

   ## New
   - Full Linux support (native engine, XDG data dirs, desktop notifications,
     tray, single-instance wake-up, keep-awake)
   - Redesigned "Ember" UI: sidebar navigation, status-edge cards, quick-pick
     chips, aggregate speed stats, bundled Inter font, new app icon
   - Auto-updating yt-dlp (daily check, verified + atomic swap)
   - Parallel downloads (1-4) with anti-bot delays kept
   - Manual queue start mode (plus automatic mode)
   - Queue drag-reorder, per-format subfolders (MP3/ M4A/ MP4/)
   - Browser cookies for age-restricted videos (Firefox, Chrome, Brave, Edge…)
   - Embedded MP4 subtitles, download archive, auto-retry failed on launch
   - Finish notification + soft chime, system tray, window geometry memory
   - History capped at the last 100 downloads

   ## Downloads
   | File | For |
   |---|---|
   | MeTube-2.0-linux.zip | Linux x86_64 - extract, `./MeTube`, no Python needed |
   | MeTube-2.0-win.zip | Windows 10/11 64-bit - extract, `MeTube.exe` |

   First launch downloads the engine (yt-dlp + ffmpeg, ~100 MB, one time).
   Windows may show a SmartScreen warning because the app is unsigned -
   "More info -> Run anyway".
   ```

5. **Attach binaries** - drag `MeTube-2.0-linux.zip` (and `MeTube-2.0-win.zip` when built) into the "Attach binaries..." box.
6. Tick **Set as the latest release**.
7. Press **Publish release**.

Done: `https://github.com/avinabasarker/MeTube/releases/latest` now serves your files, and the old 1.x release stays in the history below it.

---

## 3. Fast way - GitHub CLI

One-time: install the [gh CLI](https://cli.github.com) and run `gh auth login`.

```bash
# from the repo root, artifacts already built
gh release create v2.0.0 \
    dist/MeTube-2.0-linux.zip \
    dist/MeTube-2.0-win.zip \
    --title "MeTube 2.0" \
    --notes "MeTube 2.0 - the cross-platform release.

- Full Linux support (native engine, XDG dirs, notifications, tray)
- Redesigned Ember UI with sidebar, status-edge cards and quick-pick chips
- Auto-updating yt-dlp, parallel downloads, manual start, queue reorder
- Browser cookies, embedded MP4 subtitles, download archive, finish chime
- See the README for the full changelog."

# verify
gh release view v2.0.0
```

Notes:

- `gh release create` creates the tag for you if it doesn't exist.
- Omit a file if you haven't built the Windows artifact yet - you can add it later with `gh release upload v2.0.0 dist/MeTube-2.0-win.zip --clobber`.
- To replace a file: `gh release upload v2.0.0 <file> --clobber`.
- To delete a botched release: `gh release delete v2.0.0 --yes` (then delete the tag too: `git push origin :refs/tags/v2.0.0`).

---

## 4. After publishing - checklist

- [ ] Open the release page in an incognito window - does `MeTube-2.0-linux.zip` download?
- [ ] Extract it on a clean machine/folder, run `./MeTube` - the engine bootstrap should fetch yt-dlp + ffmpeg on first run.
- [ ] Check that `releases/latest` points to 2.0 (it redirects to the newest published non-prerelease).
- [ ] Update the repo **About** description / topics if you want ("youtube-downloader", "yt-dlp", "customtkinter", "linux", "windows").
- [ ] Old 1.x users: the README on the main branch now describes 2.0 - that is expected. The 1.x release page keeps its own old README.txt inside the zip.

## 5. Version bump workflow (for future releases)

1. Change `__version__` in `metube/__init__.py` (e.g. `2.0.1`).
2. Bump the version in `metube/ui/sidebar.py` (`v2.0` label) and in `scripts/build_ship.py` / `build_ship_win.py` folder names.
3. Tag `v2.0.1`, build both artifacts, publish. Repeat.
