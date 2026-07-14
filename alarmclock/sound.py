"""Cross-platform sound, with a graceful fallback chain.

Order of preference for one "noise burst":
    1. a user-supplied sound file played with a platform player
       (macOS ``afplay``; Linux ``paplay``/``aplay``/``ffplay``/``play``;
        Windows ``winsound.PlaySound``)
    2. the OS default beep on Windows (``winsound.MessageBeep``)
    3. the terminal bell (``\\a``) — works essentially everywhere

Nothing in here is allowed to raise: an alarm that fails to make noise should still
show its banner, never crash the watcher.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time

_DEVNULL = subprocess.DEVNULL


def _player_cmd():
    """Return an argv prefix for a CLI audio player, or None if none is found."""
    if sys.platform == "darwin":
        p = shutil.which("afplay")
        return [p] if p else None
    if sys.platform.startswith("win"):
        return None  # handled via winsound
    for name in ("paplay", "aplay", "ffplay", "play"):
        p = shutil.which(name)
        if not p:
            continue
        if name == "ffplay":
            return [p, "-nodisp", "-autoexit", "-loglevel", "quiet"]
        return [p]
    return None


def has_audio() -> bool:
    """True if we can play a real sound file (not just the bell)."""
    if sys.platform.startswith("win"):
        return True
    return _player_cmd() is not None


def _bell(times: int = 3, gap: float = 0.25) -> None:
    for _ in range(times):
        try:
            sys.stdout.write("\a")
            sys.stdout.flush()
        except Exception:
            return
        time.sleep(gap)


def make_noise(sound: str = None, quiet: bool = False) -> None:
    """Emit a single burst of alarm sound. Never raises."""
    if quiet:
        return
    try:
        if sys.platform.startswith("win"):
            import winsound
            if sound:
                # SND_FILENAME | SND_NODEFAULT, blocking so the burst is audible
                winsound.PlaySound(sound, winsound.SND_FILENAME)
            else:
                winsound.MessageBeep(-1)
            return

        if sound:
            cmd = _player_cmd()
            if cmd:
                try:
                    subprocess.run(cmd + [sound], stdout=_DEVNULL, stderr=_DEVNULL,
                                   timeout=30)
                    return
                except Exception:
                    pass  # fall through to the bell

        _bell()
    except Exception:
        # Absolute last resort — one bell, swallow anything.
        try:
            sys.stdout.write("\a")
            sys.stdout.flush()
        except Exception:
            pass
