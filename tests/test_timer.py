"""Tests for timer duration parsing."""

import unittest

from alarmclock.cli import parse_duration


class TestParseDuration(unittest.TestCase):
    def test_single_units(self):
        self.assertEqual(parse_duration("90s"), 90)
        self.assertEqual(parse_duration("10m"), 600)
        self.assertEqual(parse_duration("2h"), 7200)

    def test_combined(self):
        self.assertEqual(parse_duration("1h30m"), 5400)
        self.assertEqual(parse_duration("1h 30m 15s"), 5415)
        self.assertEqual(parse_duration("2m30s"), 150)

    def test_bare_number_is_minutes(self):
        self.assertEqual(parse_duration("45"), 45 * 60)
        self.assertEqual(parse_duration("1"), 60)

    def test_invalid(self):
        for bad in ["", "abc", "10x", "h", "m30", "1h2z"]:
            with self.assertRaises(ValueError, msg=bad):
                parse_duration(bad)

    def test_zero_rejected(self):
        with self.assertRaises(ValueError):
            parse_duration("0m")


if __name__ == "__main__":
    unittest.main()
