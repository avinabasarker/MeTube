"""Queue-finish chime: a soft two-note tone generated in-app.

The WAV is synthesised once into ``data/sounds/finish.wav`` (no audio asset
shipped) and played back with the best player available:

  Windows : winsound (stdlib)
  Linux   : paplay -> aplay -> the bundled ffplay/ffmpeg (last resort)
"""

from __future__ import annotations

import logging
import math
import os
import shutil
import struct
import subprocess
import wave

from . import config
from .utils import NO_WINDOW

log = logging.getLogger("metube.sound")

SAMPLE_RATE = 44100

# Two soft notes: A5 (880 Hz) then E6 (1318.5 Hz), gentle sine with fades.
_NOTES = [
    (880.0, 0.16, 0.32),      # freq, amplitude, duration (seconds)
    (1318.51, 0.14, 0.42),
]


def _synthesise(path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames: list[bytes] = []
    for freq, amp, duration in _NOTES:
        count = int(SAMPLE_RATE * duration)
        fade = max(1, int(SAMPLE_RATE * 0.05))
        for index in range(count):
            # Attack/decay envelope so the note never clicks.
            if index < fade:
                env = index / fade
            elif index > count - fade:
                env = max(0.0, (count - index) / fade)
            else:
                env = 1.0
            value = amp * env * math.sin(2.0 * math.pi * freq * index / SAMPLE_RATE)
            frames.append(struct.pack("<h", int(value * 32767)))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(b"".join(frames))


def _play_path(path) -> None:
    if os.name == "nt":
        try:
            import winsound

            winsound.PlaySound(
                str(path),
                winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
            )
            return
        except Exception:  # noqa: BLE001
            log.debug("winsound playback failed", exc_info=True)
            return
    for player in ("paplay", "aplay"):
        binary = shutil.which(player)
        if binary:
            try:
                subprocess.Popen(
                    [binary, str(path)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    **{"creationflags": NO_WINDOW},
                )
                return
            except OSError:
                continue
    # Last resort: the bundled ffplay (ships with the ffmpeg engine).
    ffplay = config.bundled_bin_dir() / "ffplay"
    if not ffplay.is_file():
        ffplay = config.data_bin_dir() / "ffplay"
    if ffplay.is_file() and os.access(ffplay, os.X_OK):
        try:
            subprocess.Popen(
                [str(ffplay), "-nodisp", "-autoexit", "-loglevel", "quiet", str(path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            log.debug("ffplay playback failed", exc_info=True)


def play_finish_chime(enabled: bool = True) -> bool:
    """Play the soft two-note chime. Returns True when playback started."""
    if not enabled:
        return False
    try:
        path = config.sounds_dir() / "finish.wav"
        if not path.exists() or path.stat().st_size == 0:
            _synthesise(path)
        _play_path(path)
        return True
    except Exception:  # noqa: BLE001 - a chime must never break the queue
        log.debug("chime playback failed", exc_info=True)
        return False
