"""The ringing experience: a big visible banner plus repeating sound.

Interactive (stdin is a TTY): sound repeats on a background thread while the main
thread waits for ``s`` (snooze) or ``d``/Enter (dismiss).

Non-interactive (piped/CI/tests): rings for a bounded number of seconds, then
auto-dismisses, so the program can never hang.
"""

from __future__ import annotations

import sys
import threading
import time
from datetime import datetime

from . import notify, sound

SNOOZE = "snooze"
DISMISS = "dismiss"

# A compact 5-row block font for HH:MM. Purely cosmetic; falls back to '#' if the
# terminal can't encode the block glyph.
_BLOCK = "█"
_BIG = {
    "0": ["███", "█ █", "█ █", "█ █", "███"],
    "1": ["  █", "  █", "  █", "  █", "  █"],
    "2": ["███", "  █", "███", "█  ", "███"],
    "3": ["███", "  █", "███", "  █", "███"],
    "4": ["█ █", "█ █", "███", "  █", "  █"],
    "5": ["███", "█  ", "███", "  █", "███"],
    "6": ["███", "█  ", "███", "█ █", "███"],
    "7": ["███", "  █", "  █", "  █", "  █"],
    "8": ["███", "█ █", "███", "█ █", "███"],
    "9": ["███", "█ █", "███", "  █", "███"],
    ":": ["   ", " █ ", "   ", " █ ", "   "],
}


def _render_big(text: str, fill: str = _BLOCK):
    rows = []
    for r in range(5):
        chunks = []
        for ch in text:
            glyph = _BIG.get(ch, ["   "] * 5)[r]
            if fill != _BLOCK:
                glyph = glyph.replace(_BLOCK, fill)
            chunks.append(glyph)
        rows.append("  ".join(chunks))
    return rows


def banner(label: str, when: datetime) -> str:
    width = 56
    line = "=" * width

    def center(s):
        return s.center(width)

    fill = _BLOCK
    # Detect whether stdout can encode the block glyph; if not, use '#'.
    enc = getattr(sys.stdout, "encoding", None) or "ascii"
    try:
        _BLOCK.encode(enc)
    except Exception:
        fill = "#"

    big = _render_big(when.strftime("%H:%M"), fill=fill)
    parts = [
        "",
        line,
        center("*  A L A R M  *"),
        line,
        "",
    ]
    parts += [center(row) for row in big]
    parts.append("")
    if label:
        parts.append(center(label))
    parts.append(center(when.strftime("%A, %d %b %Y  %H:%M")))
    parts.append(line)
    return "\n".join(parts)


def _is_interactive() -> bool:
    try:
        return sys.stdin.isatty()
    except Exception:
        return False


def ring(label: str, when: datetime = None, sound_path: str = None, quiet: bool = False,
         snooze_minutes: int = 9, ring_seconds: int = 60, interactive=None,
         cycle_gap: float = 0.8, desktop_notify: bool = True) -> str:
    """Ring for one alarm. Returns ``SNOOZE`` or ``DISMISS``."""
    when = when or datetime.now()
    if interactive is None:
        interactive = _is_interactive()

    try:
        print(banner(label, when))
    except Exception:
        # Never let a rendering hiccup stop the alarm from sounding.
        print(f"\n*** ALARM *** {when.strftime('%H:%M')}  {label}".rstrip())

    if desktop_notify:
        # A native OS banner, so the alarm is visible even with no terminal open.
        notify.notify("Alarm" + (f": {label}" if label else ""),
                      when.strftime("%H:%M"))

    if not interactive:
        end = time.time() + ring_seconds
        while time.time() < end:
            sound.make_noise(sound_path, quiet)
            time.sleep(cycle_gap)
        return DISMISS

    stop = threading.Event()

    def noise_loop():
        while not stop.is_set():
            sound.make_noise(sound_path, quiet)
            stop.wait(cycle_gap)

    thread = threading.Thread(target=noise_loop, daemon=True)
    thread.start()
    result = DISMISS
    try:
        prompt = f"  [s] snooze {snooze_minutes} min   /   [d] dismiss  (Enter = dismiss) > "
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("s", "snooze"):
                result = SNOOZE
                break
            if answer in ("", "d", "dismiss", "stop", "q"):
                result = DISMISS
                break
            print("  Please type 's' to snooze or 'd' to dismiss.")
    except (EOFError, KeyboardInterrupt):
        result = DISMISS
    finally:
        stop.set()
        thread.join(timeout=1.0)
    return result
