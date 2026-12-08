#!/usr/bin/env bash
# MeTube 2.0 desktop integration.
#
#   ./install-desktop.sh              add an app-menu entry ("MeTube")
#   ./install-desktop.sh --uninstall  remove the entry again
#
# Works with both the standalone build (a MeTube executable in this folder)
# and the source tree (uses run.sh). No root required - everything is
# installed under ~/.local.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/256x256/apps"
DESKTOP_FILE="$APP_DIR/metube.desktop"
ICON_FILE="$ICON_DIR/metube.png"

if [ "${1:-}" = "--uninstall" ] || [ "${1:-}" = "-u" ]; then
    rm -f "$DESKTOP_FILE" "$ICON_FILE"
    update-desktop-database "$APP_DIR" 2>/dev/null || true
    echo "MeTube desktop entry removed."
    exit 0
fi

# Pick the launcher: prefer the standalone executable, fall back to run.sh.
if [ -x "$HERE/MeTube" ]; then
    EXEC_PATH="$HERE/MeTube"
else
    chmod +x "$HERE/run.sh" 2>/dev/null || true
    EXEC_PATH="$HERE/run.sh"
fi

mkdir -p "$APP_DIR" "$ICON_DIR"

ICON_SRC="$HERE/assets/icons/app_256.png"
if [ ! -f "$ICON_SRC" ]; then
    ICON_SRC="$HERE/assets/icons/app.png"
fi
if [ -f "$ICON_SRC" ]; then
    cp "$ICON_SRC" "$ICON_FILE"
fi

cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=MeTube
GenericName=YouTube Downloader
Comment=Download YouTube links as MP3, M4A or MP4
Exec=$EXEC_PATH
Path=$HERE
Icon=$ICON_FILE
Terminal=false
Categories=Network;AudioVideo;
StartupWMClass=MeTube
EOF

chmod +x "$EXEC_PATH" 2>/dev/null || true
update-desktop-database "$APP_DIR" 2>/dev/null || true

echo "MeTube added to your application menu."
echo "  Entry: $DESKTOP_FILE"
echo "  Exec:  $EXEC_PATH"
echo "Remove again with: $HERE/install-desktop.sh --uninstall"
