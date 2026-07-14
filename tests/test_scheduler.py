"""Tests for the pure scheduling logic — the correctness spine.

All times are injected, so these tests are deterministic and never sleep.
Reference calendar (2026):
  Mon 2026-07-13, Tue 07-14, Wed 07-15, Thu 07-16, Fri 07-17, Sat 07-18, Sun 07-19, Mon 07-20
"""

import unittest
from datetime import datetime

from alarmclock.models import Alarm
from alarmclock import scheduler


def dt(y, mo, d, h=0, mi=0, s=0):
    return datetime(y, mo, d, h, mi, s)


class TestOccurrences(unittest.TestCase):
    def test_daily_previous_and_next_after_time(self):
        a = Alarm(id=1, hour=7, minute=0, days=[0, 1, 2, 3, 4, 5, 6])
        now = dt(2026, 7, 13, 8, 0)  # Monday 08:00
        self.assertEqual(scheduler.previous_occurrence(a, now), dt(2026, 7, 13, 7, 0))
        self.assertEqual(scheduler.next_occurrence(a, now), dt(2026, 7, 14, 7, 0))

    def test_daily_before_time_uses_yesterday_and_today(self):
        a = Alarm(id=1, hour=7, minute=0, days=[0, 1, 2, 3, 4, 5, 6])
        now = dt(2026, 7, 13, 6, 0)  # Monday 06:00, before 07:00
        self.assertEqual(scheduler.previous_occurrence(a, now), dt(2026, 7, 12, 7, 0))
        self.assertEqual(scheduler.next_occurrence(a, now), dt(2026, 7, 13, 7, 0))

    def test_weekdays_skip_over_weekend(self):
        a = Alarm(id=1, hour=9, minute=0, days=[0, 1, 2, 3, 4])  # Mon-Fri
        now = dt(2026, 7, 18, 10, 0)  # Saturday 10:00
        self.assertEqual(scheduler.previous_occurrence(a, now), dt(2026, 7, 17, 9, 0))  # Fri
        self.assertEqual(scheduler.next_occurrence(a, now), dt(2026, 7, 20, 9, 0))      # Mon

    def test_once_scheduled_datetime(self):
        a = Alarm(id=1, hour=8, minute=0, days=[], date="2026-07-14")
        before = dt(2026, 7, 14, 7, 59)
        at = dt(2026, 7, 14, 8, 0, 10)
        self.assertIsNone(scheduler.previous_occurrence(a, before))
        self.assertEqual(scheduler.next_occurrence(a, before), dt(2026, 7, 14, 8, 0))
        self.assertEqual(scheduler.previous_occurrence(a, at), dt(2026, 7, 14, 8, 0))
        self.assertIsNone(scheduler.next_occurrence(a, at))  # already passed


class TestShouldFire(unittest.TestCase):
    def setUp(self):
        self.alarm = Alarm(id=1, hour=7, minute=0, days=[0, 1, 2, 3, 4, 5, 6])

    def test_fires_within_grace(self):
        now = dt(2026, 7, 13, 7, 0, 30)
        occ = scheduler.should_fire(self.alarm, now)
        self.assertEqual(occ, dt(2026, 7, 13, 7, 0))

    def test_no_double_fire_same_occurrence(self):
        now = dt(2026, 7, 13, 7, 0, 30)
        occ = scheduler.should_fire(self.alarm, now)
        self.alarm.last_triggered = occ.isoformat()
        later = dt(2026, 7, 13, 7, 0, 50)
        self.assertIsNone(scheduler.should_fire(self.alarm, later))

    def test_fires_again_next_day(self):
        self.alarm.last_triggered = dt(2026, 7, 13, 7, 0).isoformat()
        tomorrow = dt(2026, 7, 14, 7, 0, 15)
        self.assertEqual(scheduler.should_fire(self.alarm, tomorrow), dt(2026, 7, 14, 7, 0))

    def test_stale_alarm_outside_grace_does_not_fire(self):
        now = dt(2026, 7, 13, 7, 5, 0)  # 5 minutes late
        self.assertIsNone(scheduler.should_fire(self.alarm, now))

    def test_disabled_never_fires(self):
        self.alarm.enabled = False
        now = dt(2026, 7, 13, 7, 0, 10)
        self.assertIsNone(scheduler.should_fire(self.alarm, now))

    def test_boundary_exactly_on_time(self):
        now = dt(2026, 7, 13, 7, 0, 0)
        self.assertEqual(scheduler.should_fire(self.alarm, now), dt(2026, 7, 13, 7, 0))

    def test_custom_grace(self):
        now = dt(2026, 7, 13, 7, 1, 30)  # 90s late
        self.assertIsNone(scheduler.should_fire(self.alarm, now, grace_seconds=60))
        self.assertEqual(scheduler.should_fire(self.alarm, now, grace_seconds=120),
                         dt(2026, 7, 13, 7, 0))

    def test_once_fires_once_then_not(self):
        a = Alarm(id=2, hour=8, minute=0, days=[], date="2026-07-14")
        now = dt(2026, 7, 14, 8, 0, 20)
        occ = scheduler.should_fire(a, now)
        self.assertEqual(occ, dt(2026, 7, 14, 8, 0))
        a.last_triggered = occ.isoformat()
        self.assertIsNone(scheduler.should_fire(a, dt(2026, 7, 14, 8, 0, 40)))


if __name__ == "__main__":
    unittest.main()
