#!/usr/bin/env bash
# Smoke-test the packaged binary: boot it under Xvfb, confirm it stays alive,
# then terminate and inspect its log.
set -u
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

rm -rf /tmp/mt_packaged
mkdir -p /tmp/mt_packaged/data
cp -r bin /tmp/mt_packaged/data/bin

(Xvfb :99 -screen 0 1280x800x24 >/tmp/xvfb.log 2>&1 &)
sleep 1.5

DISPLAY=:99 METUBE_DATA_DIR=/tmp/mt_packaged/data ./dist/MeTube >/tmp/packaged_out.log 2>&1 &
APP_PID=$!
sleep 15

if kill -0 "$APP_PID" 2>/dev/null; then
    echo "PACKAGED-ALIVE"
else
    echo "PACKAGED-DIED"
fi

# Window present on the display?
DISPLAY=:99 xwininfo -root -tree 2>/dev/null | grep -i metube | head -3 || true

kill "$APP_PID" 2>/dev/null
sleep 2
kill -9 "$APP_PID" 2>/dev/null || true
echo "---- app output ----"
tail -15 /tmp/packaged_out.log
echo "---- data dir ----"
ls /tmp/mt_packaged/data 2>/dev/null
