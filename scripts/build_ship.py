"""Build and assemble the shipped Linux folder for MeTube 2.0.

    python3 scripts/build_ship.py

Steps:
  1. regenerate assets if missing (scripts/make_assets.py)
  2. PyInstaller onefile (windowed) build of app.py
  3. assemble dist/MeTube2.0-linux/ = MeTube + README.txt + install-desktop.sh
     + run.sh + assets/icons + assets/fonts (engine auto-downloads on first run)
  4. verify the layout and that data/ was NOT pre-shipped
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHIP = ROOT / "dist" / "MeTube2.0-linux"
TEXT_KW = {"encoding": "utf-8", "errors": "replace"}


def run(cmd: list[str], timeout: int = 1800) -> tuple[int, str]:
    print(f"$ {' '.join(cmd)}", flush=True)
    started = time.monotonic()
    proc = subprocess.run(
        cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout, **TEXT_KW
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
    problems: list[str] = []
    py = sys.executable

    # ---- 1. assets ---------------------------------------------------------
    if not (ROOT / "assets" / "icons" / "app.png").exists():
        rc, _ = run([py, "scripts/make_assets.py"])
        if rc != 0:
            problems.append("could not generate assets")

    # ---- 2. PyInstaller ----------------------------------------------------
    dist = (ROOT / "dist").resolve()
    work = (ROOT / "build" / "_pyi").resolve()
    spec_dir = (ROOT / "build").resolve()
    for stale in (dist / "MeTube", dist / "MeTube.app"):
        if stale.is_dir():
            shutil.rmtree(stale, ignore_errors=True)
        elif stale.exists():
            stale.unlink()

    rc, pyi_out = run(
        [
            py, "-m", "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--windowed",
            "--name", "MeTube",
            # CustomTkinter ships JSON themes + fonts as package data.
            "--collect-data", "customtkinter",
            # tkinterdnd2 bundles the tkdnd extension + OS libraries.
            "--collect-all", "tkinterdnd2",
            # Bundled Inter fonts + icons.
            "--add-data", f"{(ROOT / 'assets').resolve()}:assets",
            "--hidden-import", "psutil",
            "--hidden-import", "pystray._xorg",
            "--hidden-import", "pystray._util",
            # Pillow: nothing imports PIL._tkinter_finder statically, but the
            # _imagingtk extension loads it at runtime to register the
            # "PyImagingPhoto" Tcl command (used by every CTkImage).
            "--hidden-import", "PIL._tkinter_finder",
            "--hidden-import", "PIL._imagingtk",
            "--distpath", str(dist),
            "--workpath", str(work),
            "--specpath", str(spec_dir),
            str(ROOT / "app.py"),
        ],
        timeout=2400,
    )
    exe = dist / "MeTube"
    if rc != 0 or not exe.exists():
        problems.append(f"PyInstaller failed (exit {rc}); see output above")
        print("\n".join(problems))
        return 1

    # ---- 3. assemble the ship folder ---------------------------------------
    if SHIP.exists():
        shutil.rmtree(SHIP, ignore_errors=True)
    SHIP.mkdir(parents=True)

    shutil.copy2(exe, SHIP / "MeTube")
    exe.chmod(0o755)
    shutil.copy2(ROOT / "README.txt", SHIP / "README.txt")
    for script in ("install-desktop.sh", "run.sh"):
        source = ROOT / script
        if source.exists():
            target = SHIP / script
            shutil.copy2(source, target)
            target.chmod(0o755)
    shutil.copytree(ROOT / "assets" / "icons", SHIP / "assets" / "icons",
                    dirs_exist_ok=True)

    # ---- 4. verify the layout ----------------------------------------------
    must_exist = {"MeTube", "README.txt", "install-desktop.sh", "assets"}
    actual = {p.name for p in SHIP.iterdir()}
    for name in must_exist:
        if name not in actual:
            problems.append(f"dist/MeTube2.0-linux/{name} missing")
    if (SHIP / "data").exists():
        problems.append("data/ was pre-shipped - it must be created on first run only")

    print("\n================ shipped layout ================")
    total = 0
    for path in sorted(SHIP.rglob("*")):
        if path.is_file():
            size = path.stat().st_size
            total += size
            print(
                f"  {path.relative_to(SHIP)}  {size:,} bytes  "
                f"sha256:{sha256_prefix(path)[:16]}"
            )
    print(f"  total {total:,} bytes")
    print("================================================")

    if problems:
        print("\nPROBLEMS:")
        for item in problems:
            print(f"  - {item}")
        return 1
    print("\nBUILD OK: dist/MeTube2.0-linux is ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
