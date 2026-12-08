#!/usr/bin/env python3
"""Minimal X11 window manager used for testing (python-xlib).

Does what X requires of a WM: owns SubstructureRedirect on the root and
grants map / configure requests. It also REPORTS the condition that strands
CTk dialogs on real desktops: a map request for a transient whose leader
window is still unmapped (GNOME/Mutter is known to leave such dialogs
invisible). The test asserts that report stays empty.

Usage: xlib_wm.py [display]   (default :98)
"""
import sys

from Xlib import X

dpy = display = None
from Xlib import display as _display  # noqa: E402

dpy = _display.Display(sys.argv[1] if len(sys.argv) > 1 else ":98")
root = dpy.screen().root
root.change_attributes(event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
dpy.sync()

count = 0
print("WM-READY", flush=True)

while True:
    ev = dpy.next_event()
    try:
        if ev.type == X.MapRequest:
            w = ev.window
            try:
                leader = w.get_wm_transient_for()
            except Exception:
                leader = None
            if leader is not None:
                try:
                    if leader.get_attributes().map_state == 0:
                        count += 1
                        print(
                            f"TRANSIENT-UNMAPPED #{count}: map request for "
                            f"0x{w.id:x} whose leader 0x{leader.id:x} is unmapped",
                            flush=True,
                        )
                except Exception:
                    pass
            w.map()
            dpy.sync()
        elif ev.type == X.ConfigureRequest:
            ev.window.configure(
                x=ev.x, y=ev.y, width=ev.width, height=ev.height, border_width=0
            )
            dpy.sync()
    except Exception as exc:  # never let the WM die mid-test
        print("WM-ERROR", exc, flush=True)
