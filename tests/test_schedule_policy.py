import unittest
from xml.etree import ElementTree as ET
from abenext_connect.finance.schedule_policy import interval_for, authorized, due
from abenext_connect.finance.desktop_probe_protocol import qwc


class ScheduleTests(unittest.TestCase):
    def test_interval(self):
        self.assertEqual(interval_for("Hourly"), 60)
        for value in ("Daily", "Manual", "5 minutes"):
            with self.assertRaises(ValueError):
                interval_for(value)

    def test_expiry(self):
        self.assertTrue(authorized(1, "200", 100))
        self.assertFalse(authorized(0, "200", 100))
        self.assertFalse(authorized(1, "100", 100))
        self.assertFalse(authorized(1, "nan", 100))

    def test_due(self):
        self.assertTrue(due("100", 15, 1000))
        self.assertFalse(due("100", 15, 999))
        self.assertFalse(due("100", 1, 1000))

    def test_read_only_qwc_schedule(self):
        root = ET.fromstring(qwc("https://test.example", "abc",
             "00000000-0000-0000-0000-000000000001",
             "00000000-0000-0000-0000-000000000002", "Test", interval_minutes=15))
        self.assertEqual(root.findtext("Scheduler/RunEveryNMinutes"), "15")
        self.assertEqual(root.findtext("IsReadOnly"), "true")
        self.assertIsNone(root.find("Password"))
