"""Tests for JSON persistence."""

import os
import tempfile
import unittest

from alarmclock.models import Alarm
from alarmclock.storage import Store


class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "sub", "alarms.json")  # nested dir must be created

    def test_add_assigns_increasing_ids(self):
        s = Store(self.path)
        a1 = s.add(Alarm.create(7, 0))
        a2 = s.add(Alarm.create(8, 30))
        self.assertEqual((a1.id, a2.id), (1, 2))
        self.assertEqual(s.next_id, 3)

    def test_save_and_reload_round_trip(self):
        s = Store(self.path)
        s.add(Alarm.create(7, 0, days=[0, 1, 2, 3, 4], label="Wake"))
        s.add(Alarm.create(22, 30, label="Sleep"))
        s.save()

        s2 = Store(self.path)
        self.assertEqual(len(s2), 2)
        self.assertEqual(s2.next_id, 3)
        self.assertEqual(s2.get(1).label, "Wake")
        self.assertEqual(s2.get(1).days, [0, 1, 2, 3, 4])
        self.assertEqual(s2.get(2).label, "Sleep")

    def test_ids_stable_after_remove(self):
        s = Store(self.path)
        s.add(Alarm.create(7, 0))
        s.add(Alarm.create(8, 0))
        s.add(Alarm.create(9, 0))
        self.assertTrue(s.remove(2))
        self.assertFalse(s.remove(999))
        s.save()

        s2 = Store(self.path)
        self.assertEqual([a.id for a in s2.alarms], [1, 3])
        self.assertEqual(s2.next_id, 4)  # ids are not recycled

    def test_save_is_atomic_no_tmp_left(self):
        s = Store(self.path)
        s.add(Alarm.create(6, 0))
        s.save()
        self.assertTrue(os.path.exists(self.path))
        self.assertFalse(os.path.exists(self.path + ".tmp"))

    def test_missing_file_loads_empty(self):
        s = Store(os.path.join(self.tmp, "does-not-exist.json"))
        self.assertEqual(len(s), 0)
        self.assertEqual(s.next_id, 1)


if __name__ == "__main__":
    unittest.main()
