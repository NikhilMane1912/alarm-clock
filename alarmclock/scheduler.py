"""Pure scheduling logic.

Every function here is a pure function of its arguments — no ``sleep``, no
``datetime.now()``, no I/O. The caller injects ``now``. That keeps the
correctness-critical decisions fully unit-testable and deterministic.
"""

from __future__ import annotations

from datetime import datetime, timedelta

# How long after a scheduled time we are still willing to fire. This makes the
# watcher tolerant of loop jitter and short sleeps, while refusing to fire alarms
# that are long overdue (e.g. the watcher was started hours late).
GRACE_SECONDS = 120


def _scheduled_once(alarm) -> "datetime | None":
    """The concrete datetime of a one-off alarm, or None if it has no date."""
    if not alarm.date:
        return None
    y, m, d = (int(x) for x in alarm.date.split("-"))
    return datetime(y, m, d, alarm.hour, alarm.minute)


def previous_occurrence(alarm, now: datetime) -> "datetime | None":
    """The most recent scheduled datetime at or before ``now`` (else None)."""
    if alarm.is_recurring():
        cand = now.replace(hour=alarm.hour, minute=alarm.minute, second=0, microsecond=0)
        if cand > now:
            cand -= timedelta(days=1)
        for _ in range(8):  # bounded: a matching weekday is at most 7 days back
            if cand.weekday() in alarm.days:
                return cand
            cand -= timedelta(days=1)
        return None
    sdt = _scheduled_once(alarm)
    if sdt is None:
        return None
    return sdt if sdt <= now else None


def next_occurrence(alarm, now: datetime) -> "datetime | None":
    """The soonest scheduled datetime at or after ``now`` (else None).

    Used for display (``list`` / ``next``). One-off alarms whose time has passed
    return None.
    """
    if alarm.is_recurring():
        cand = now.replace(hour=alarm.hour, minute=alarm.minute, second=0, microsecond=0)
        if cand < now:
            cand += timedelta(days=1)
        for _ in range(8):
            if cand.weekday() in alarm.days:
                return cand
            cand += timedelta(days=1)
        return None
    sdt = _scheduled_once(alarm)
    if sdt is None:
        return None
    return sdt if sdt >= now else None


def should_fire(alarm, now: datetime, grace_seconds: int = GRACE_SECONDS):
    """Return the occurrence to fire, or None.

    Fires iff the most recent occurrence is within the grace window and is newer
    than the last one we already fired. The caller is responsible for recording
    ``alarm.last_triggered = returned_occurrence.isoformat()`` after ringing.
    """
    if not alarm.enabled:
        return None
    occ = previous_occurrence(alarm, now)
    if occ is None:
        return None
    if (now - occ).total_seconds() > grace_seconds:
        return None
    if alarm.last_triggered:
        last = datetime.fromisoformat(alarm.last_triggered)
        if occ <= last:
            return None
    return occ
