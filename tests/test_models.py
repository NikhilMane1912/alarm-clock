"""Tests for parsing and the Alarm data model."""

import unittest

from alarmclock.models import Alarm, parse_repeat, parse_time


class TestParseTime(unittest.TestCase):
    def test_24_hour(self):
        self.assertEqual(parse_time("07:00"), (7, 0))
        self.assertEqual(parse_time("7:30"), (7, 30))
        self.assertEqual(parse_time("23:59"), (23, 59))
        self.assertEqual(parse_time("0:00"), (0, 0))

    def test_12_hour(self):
        self.assertEqual(parse_time("7am"), (7, 0))
        self.assertEqual(parse_time("7:30 AM"), (7, 30))
        self.assertEqual(parse_time("12am"), (0, 0))   # midnight
        self.assertEqual(parse_time("12pm"), (12, 0))  # noon
        self.assertEqual(parse_time("10:15pm"), (22, 15))
        self.assertEqual(parse_time("1 pm"), (13, 0))

    def test_invalid(self):
        for bad in ["25:00", "07:60", "abc", "13pm", "0pm", "", ":30"]:
            with self.assertRaises(ValueError, msg=bad):
                parse_time(bad)


class TestParseRepeat(unittest.TestCase):
    def test_keywords(self):
        self.assertEqual(parse_repeat("once"), [])
        self.assertEqual(parse_repeat(""), [])
        self.assertEqual(parse_repeat("daily"), [0, 1, 2, 3, 4, 5, 6])
        self.assertEqual(parse_repeat("weekdays"), [0, 1, 2, 3, 4])
        self.assertEqual(parse_repeat("weekends"), [5, 6])

    def test_lists_and_ranges(self):
        self.assertEqual(parse_repeat("mon,wed,fri"), [0, 2, 4])
        self.assertEqual(parse_repeat("Mon Tue"), [0, 1])
        self.assertEqual(parse_repeat("mon-fri"), [0, 1, 2, 3, 4])
        self.assertEqual(parse_repeat("sat-sun"), [5, 6])
        self.assertEqual(parse_repeat("fri-mon"), [0, 4, 5, 6])  # wraps across the week

    def test_invalid(self):
        for bad in ["xyz", "mon,funday", "abc-fri"]:
            with self.assertRaises(ValueError, msg=bad):
                parse_repeat(bad)


class TestAlarmModel(unittest.TestCase):
    def test_repeat_str(self):
        self.assertEqual(Alarm(1, 7, 0, days=[]).repeat_str(), "once")
        self.assertEqual(Alarm(1, 7, 0, days=[0, 1, 2, 3, 4, 5, 6]).repeat_str(), "daily")
        self.assertEqual(Alarm(1, 7, 0, days=[0, 1, 2, 3, 4]).repeat_str(), "weekdays")
        self.assertEqual(Alarm(1, 7, 0, days=[5, 6]).repeat_str(), "weekends")
        self.assertEqual(Alarm(1, 7, 0, days=[0, 2, 4]).repeat_str(), "Mon,Wed,Fri")

    def test_time_str(self):
        self.assertEqual(Alarm(1, 7, 5, days=[]).time_str(), "07:05")
        self.assertEqual(Alarm(1, 23, 0, days=[]).time_str(), "23:00")

    def test_is_recurring(self):
        self.assertFalse(Alarm(1, 7, 0, days=[]).is_recurring())
        self.assertTrue(Alarm(1, 7, 0, days=[0]).is_recurring())

    def test_serialization_round_trip(self):
        a = Alarm.create(7, 30, days=[0, 2, 4], label="Gym", snooze_minutes=5)
        a.id = 42
        restored = Alarm.from_dict(a.to_dict())
        self.assertEqual(restored, a)

    def test_from_dict_ignores_unknown_keys(self):
        a = Alarm.from_dict({"id": 1, "hour": 6, "minute": 15, "days": [0],
                             "bogus": "ignored"})
        self.assertEqual((a.id, a.hour, a.minute, a.days), (1, 6, 15, [0]))


if __name__ == "__main__":
    unittest.main()
