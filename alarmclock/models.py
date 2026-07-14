"""Data model and input parsing for the alarm clock.

Nothing here touches the filesystem or the clock (except ``Alarm.created_at`` when a
caller chooses to stamp it). Parsing helpers raise ``ValueError`` with friendly messages
so the CLI layer can surface them directly.
"""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass, field
from datetime import datetime

# weekday() convention: Monday == 0 ... Sunday == 6
DAY_ABBR = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
DAY_FULL = [
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
]

WEEKDAYS = [0, 1, 2, 3, 4]
WEEKENDS = [5, 6]
ALL_DAYS = [0, 1, 2, 3, 4, 5, 6]


# --------------------------------------------------------------------------- #
# Parsing helpers
# --------------------------------------------------------------------------- #
_TIME_RE = re.compile(r"^(\d{1,2})(?::(\d{2}))?\s*(am|pm)?$")


def parse_time(text: str):
    """Parse a clock time into ``(hour, minute)`` in 24h form.

    Accepts ``07:00``, ``7:00``, ``7``, ``7am``, ``10:30pm`` (case/space-insensitive).
    """
    if text is None:
        raise ValueError("no time given")
    m = _TIME_RE.match(text.strip().lower())
    if not m:
        raise ValueError(
            f"could not understand time {text!r} (try 07:00, 7:30am, 10:15pm)"
        )
    hour = int(m.group(1))
    minute = int(m.group(2) or 0)
    ampm = m.group(3)

    if ampm:
        if not 1 <= hour <= 12:
            raise ValueError(f"12-hour time needs an hour of 1-12, got {hour}")
        if ampm == "am":
            hour = 0 if hour == 12 else hour
        else:  # pm
            hour = 12 if hour == 12 else hour + 12

    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"time out of range: {hour:02d}:{minute:02d}")
    return hour, minute


def _parse_day_token(tok: str) -> int:
    key = tok.strip().lower()[:3]
    if key in DAY_ABBR:
        return DAY_ABBR.index(key)
    raise ValueError(f"unknown day {tok!r} (use mon, tue, ... sun)")


def parse_repeat(spec: str):
    """Turn a repeat spec into a sorted list of weekday integers.

    ``once`` / empty -> ``[]``. Also accepts ``daily``, ``weekdays``, ``weekends``,
    comma/space lists (``mon,wed,fri``), and ranges (``mon-fri``).
    """
    if spec is None:
        return []
    s = spec.strip().lower()
    if s in ("", "once", "none"):
        return []
    if s == "daily":
        return list(ALL_DAYS)
    if s == "weekdays":
        return list(WEEKDAYS)
    if s in ("weekend", "weekends"):
        return list(WEEKENDS)

    days = set()
    for part in re.split(r"[,\s]+", s):
        if not part:
            continue
        if "-" in part:  # range, e.g. mon-fri
            lo_s, hi_s = part.split("-", 1)
            lo, hi = _parse_day_token(lo_s), _parse_day_token(hi_s)
            i = lo
            # walk forward with week wrap-around (fri-mon -> fri,sat,sun,mon)
            while True:
                days.add(i)
                if i == hi:
                    break
                i = (i + 1) % 7
        else:
            days.add(_parse_day_token(part))
    return sorted(days)


# --------------------------------------------------------------------------- #
# Alarm model
# --------------------------------------------------------------------------- #
@dataclass
class Alarm:
    id: int
    hour: int
    minute: int
    days: list = field(default_factory=list)  # empty => one-off
    date: str = None                          # 'YYYY-MM-DD' for one-off alarms
    label: str = ""
    enabled: bool = True
    sound: str = None                         # path to a custom sound file
    snooze_minutes: int = 9
    last_triggered: str = None                # ISO timestamp of last fired occurrence
    created_at: str = ""

    def is_recurring(self) -> bool:
        return bool(self.days)

    def time_str(self) -> str:
        return f"{self.hour:02d}:{self.minute:02d}"

    def repeat_str(self) -> str:
        if not self.days:
            return "once"
        s = set(self.days)
        if s == set(ALL_DAYS):
            return "daily"
        if s == set(WEEKDAYS):
            return "weekdays"
        if s == set(WEEKENDS):
            return "weekends"
        return ",".join(DAY_ABBR[d].capitalize() for d in sorted(s))

    # -- serialization ----------------------------------------------------- #
    def to_dict(self) -> dict:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Alarm":
        known = {f.name for f in dataclasses.fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in known})

    @classmethod
    def create(cls, hour, minute, days=None, date=None, label="", sound=None,
               snooze_minutes=9, enabled=True, id=0):
        """Build a new alarm, stamping ``created_at`` with the current time."""
        return cls(
            id=id,
            hour=hour,
            minute=minute,
            days=sorted(days) if days else [],
            date=date,
            label=label,
            enabled=enabled,
            sound=sound,
            snooze_minutes=snooze_minutes,
            last_triggered=None,
            created_at=datetime.now().replace(microsecond=0).isoformat(),
        )
