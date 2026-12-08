"""Build and assemble the shipped Windows folder for MeTube 2.0.

Run on WINDOWS (PyInstaller cannot cross-compile):

    python scripts\\build_ship_win.py

Produces dist\\MeTube2.0-win\\ = MeTube.exe + README.txt + install helper +
assets (engine auto-downloads on first run, same as the Linux build).
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHIP = ROOT / "dist" / "MeTube2.0-win"
TEXT_KW = {"encoding": "utf-8", "errors": "replace"}


def run(cmd: list, timeout: int = 1800) -> tuple:
    print(f"$ {' '.join(str(c) for c in cmd)}", flush=True)
    started = time.monotonic()
    proc = subprocess.run(
        [str(c) for c in cmd], cwd=str(ROOT), capture_output=True, text=True, **TEXT_KW
    )
    body = ((proc.stdout or "") + (proc.stderr or "")).strip()
    print(body[-3000:], flush=True)
    print(f"  -> exit {proc.returncode} in {time.monotonic() - started:.1f}s", flush=True)
    return proc.returncode, body


def sha256_prefix(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    problems: list = []
    py = sys.executable
    sep = ";" if sys.platform == "win32" else ":"

    # ---- 1. assets ---------------------------------------------------------
    if not (ROOT / "assets" / "icons" / "app.png").exists():
        rc, _ = run([py, "scripts/make_assets.py"])
        if rc != 0:
            problems.append("could not generate assets")

    # ---- 2. PyInstaller ----------------------------------------------------
    dist = (ROOT / "dist").resolve()
    work = (ROOT / "build" / "_pyi").resolve()
    spec_dir = (ROOT / "build").resolve()
    exe = dist / "MeTube.exe"
    if exe.exists():
        exe.unlink()

    rc, _ = run(
        [
            py, "-m", "PyInstaller",
            "--noconfirm", "--clean",
            "--onefile", "--noconsole",
            "--name", "MeTube",
            "--icon", str((ROOT / "assets" / "icons" / "icon.ico").resolve()),
            "--version-file", str((ROOT / "version_info.txt").resolve()),
            "--collect-data", "customtkinter",
            "--collect-all", "tkinterdnd2",
            "--add-data", f"{(ROOT / 'assets').resolve()}{sep}assets",
            "--hidden-import", "psutil",
            "--hidden-import", "winotify",
            # Pillow: nothing imports PIL._tkinter_finder statically, but the
            # _imagingtk extension loads it at runtime (CTkImage support).
            "--hidden-import", "PIL._tkinter_finder",
            "--hidden-import", "PIL._imagingtk",
            "--distpath", str(dist),
            "--workpath", str(work),
            "--specpath", str(spec_dir),
            str(ROOT / "app.py"),
        ],
        timeout=2400,
    )
    if rc != 0 or not exe.exists():
        problems.append(f"PyInstaller failed (exit {rc})")
        print("\n".join(problems))
        return 1

    # ---- 3. assemble the ship folder ---------------------------------------
    if SHIP.exists():
        shutil.rmtree(SHIP, ignore_errors=True)
    SHIP.mkdir(parents=True)

    shutil.copy2(exe, SHIP / "MeTube.exe")
    shutil.copy2(ROOT / "README.txt", SHIP / "README.txt")
    shutil.copy2(ROOT / "run.bat", SHIP / "run.bat")
    shutil.copytree(ROOT / "assets" / "icons", SHIP / "assets" / "icons",
                    dirs_exist_ok=True)

    # ---- 4. verify ----------------------------------------------------------
    for name in ("MeTube.exe", "README.txt", "run.bat"):
        if not (SHIP / name).exists():
            problems.append(f"{name} missing")
    if (SHIP / "data").exists():
        problems.append("data/ was pre-shipped - must be created on first run only")

    print("\n================ shipped layout ================")
    total = 0
    for path in sorted(SHIP.rglob("*")):
        if path.is_file():
            size = path.stat().st_size
            total += size
            print(f"  {path.relative_to(SHIP)}  {size:,} bytes  "
                  f"sha256:{sha256_prefix(path)[:16]}")
    print(f"  total {total:,} bytes")
    print("================================================")

    if problems:
        print("\nPROBLEMS:")
        for item in problems:
            print(f"  - {item}")
        return 1
    print("\nBUILD OK: dist\\MeTube2.0-win is ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
