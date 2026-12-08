#!/usr/bin/env python3
"""First-run flow test against a REAL window manager (xlib_wm.py on :98).

Reproduces the desktop hang reported with the shipped build: on first launch
the app must show the main window, the first-run folder dialog must actually
map, and confirming it must complete startup. Also asserts the WM never saw
a "transient whose leader is unmapped" map request (the Mutter-hostile
condition behind the original hang).

Run:  Xvfb :98 -screen 0 1280x800x24 &  then  DISPLAY=:98 python3 scripts/firstrun_wm_test.py
"""
import json
import logging
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

DATA = Path(tempfile.mkdtemp(prefix="mt_firstrun_"))
(DATA / "bin").mkdir()
for f in (PROJECT / "bin").iterdir():
    os.symlink(f.resolve(), DATA / "bin" / f.name)

os.environ.update(DISPLAY=":98", METUBE_DATA_DIR=str(DATA))

# --- start the WM and wait until it owns the root -------------------------
wm_log = DATA / "wm.log"
wm = subprocess.Popen(
    [sys.executable, str(PROJECT / "scripts" / "xlib_wm.py"), ":98"],
    stdout=open(wm_log, "w"), stderr=subprocess.STDOUT,
    env=dict(os.environ),
)
for _ in range(40):
    if "WM-READY" in wm_log.read_text():
        break
    time.sleep(0.25)
else:
    raise SystemExit("xlib WM never became ready")

# --- import app AFTER the display env is set ------------------------------
from app import App  # noqa: E402
from metube.ui import dialogs  # noqa: E402

# Patch the dialog so that, 1.5 s after it opens, it "presses" its own
# Save-and-continue button. after() callbacks are serviced inside the
# wait_window() event loop in App.__init__, so this fires while the
# constructor is still blocked — exactly like a real user click.
state: dict = {}

orig_init = dialogs.FirstRunDialog.__init__


def patched_init(self, master, folder):
    orig_init(self, master, folder)
    state["master_mapped_at_dialog"] = bool(master.winfo_ismapped())
    self.after(1500, self._auto_confirm)


def auto_confirm(self):
    state["dialog_mapped"] = bool(self.winfo_ismapped())
    state["dialog_viewable"] = bool(self.winfo_viewable())
    self._confirm()


dialogs.FirstRunDialog.__init__ = patched_init
dialogs.FirstRunDialog._auto_confirm = auto_confirm

app_log = DATA / "applog.txt"
handler = logging.FileHandler(app_log)
logging.getLogger("metube").addHandler(handler)
logging.getLogger("metube").setLevel(logging.DEBUG)

# Blocks inside wait_window until the auto-confirm fires.
app = App(skip_modals=False, autostart=False)
for _ in range(10):
    try:
        app.update()
    except Exception:
        break
    time.sleep(0.1)

checks = []


def ok(name, cond):
    checks.append((name, bool(cond)))
    print(("OK   " if cond else "FAIL ") + name)


ok("main window mapped BEFORE the dialog was created", state.get("master_mapped_at_dialog"))
ok("dialog mapped by the WM", state.get("dialog_mapped"))
ok("dialog viewable on screen", state.get("dialog_viewable"))
ok("main window mapped after startup", app.winfo_ismapped())
ok("dialog mapped naturally (watchdog not needed)",
   "did not map on its own" not in app_log.read_text())

settings = json.loads((DATA / "settings.json").read_text()) if (DATA / "settings.json").exists() else {}
ok("first_run flag cleared", settings.get("first_run") is False)
ok("download folder saved to settings", bool(settings.get("download_folder")))
ok("queue view built", "queue" in app._views)
ok("'first run complete' logged", "first run complete" in app_log.read_text())

wm.terminate()
try:
    wm.wait(timeout=5)
except subprocess.TimeoutExpired:
    wm.kill()
wm_text = wm_log.read_text()
ok("WM never saw a transient-of-unmapped map request", "TRANSIENT-UNMAPPED" not in wm_text)

try:
    app.destroy()
except Exception:
    pass

failed = [n for n, c in checks if not c]
print(f"\nFIRST-RUN WM TEST: {len(checks) - len(failed)}/{len(checks)} passed")
if failed:
    print("failed:", *failed, sep="\n  - ")
    print("\n--- WM log ---\n", wm_text[-1500:])
    raise SystemExit(1)
