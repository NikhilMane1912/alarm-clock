"""Generate a default ringtone as a real WAV file — using only the standard library.

We don't ship an audio file (licensing, and binaries don't belong in a repo like this).
Instead we synthesize a short, classic "beep-beep-beep" alarm tone with the ``wave`` module
the first time it's needed and cache it next to the alarm store. A real audio player then
loops it while the alarm rings. If synthesis or playback isn't possible we fall back to the
terminal bell (handled in ``sound.py``).
"""

from __future__ import annotations

import array
import math
import os
import sys
import wave

FRAMERATE = 22050  # Hz — plenty for a beep, keeps the file tiny
_SAMPLE_MAX = 32767


def _tone(freq: float, ms: int, volume: float = 0.6):
    """A sine tone with short fade in/out to avoid clicks."""
    n = int(FRAMERATE * ms / 1000)
    fade = max(1, int(0.008 * FRAMERATE))  # ~8 ms
    samples = array.array("h")
    for i in range(n):
        env = 1.0
        if i < fade:
            env = i / fade
        elif i > n - fade:
            env = max(0.0, (n - i) / fade)
        samples.append(int(volume * env * _SAMPLE_MAX * math.sin(2 * math.pi * freq * i / FRAMERATE)))
    return samples


def _silence(ms: int):
    return array.array("h", [0] * int(FRAMERATE * ms / 1000))


def _pattern():
    """Three rising beeps then a short gap — recognisably an alarm, ~1.4 s long."""
    seq = array.array("h")
    for freq in (988, 1319, 1568):  # B5, E6, G6
        seq += _tone(freq, 140)
        seq += _silence(70)
    seq += _silence(450)
    return seq


def generate(path: str) -> str:
    """Write the ringtone WAV to ``path`` (overwriting)."""
    frames = _pattern()
    if sys.byteorder == "big":  # WAV is little-endian
        frames.byteswap()
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)  # 16-bit
        w.setframerate(FRAMERATE)
        w.writeframes(frames.tobytes())
    return path


def default_ringtone_path(config_dir: str):
    """Return a cached default ringtone, generating it on first use.

    Returns None if it can't be created (caller then falls back to the bell).
    """
    path = os.path.join(config_dir, "default_ringtone.wav")
    if os.path.exists(path):
        return path
    try:
        os.makedirs(config_dir, exist_ok=True)
        return generate(path)
    except Exception:
        return None
