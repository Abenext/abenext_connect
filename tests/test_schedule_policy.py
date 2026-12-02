import unittest
from abenext_connect.sync import schedule_policy as s

class SchedulePolicyTests(unittest.TestCase):
    def test_slots(self):
        s.settings("QuickBooks Online","15 minutes",True)
        self.assertEqual(s.next_slot(901,"15 minutes"),1800)
        self.assertTrue(s.due(True,"Hourly",3600,3600))
        self.assertFalse(s.due(False,"Hourly",3600,3600))
        self.assertFalse(s.due(True,"Manual",3600,3600))
        with self.assertRaises(ValueError):s.settings("ShareFile","Manual",True)
    def test_stale(self):
        self.assertTrue(s.stale("Running",0,1800))
        self.assertFalse(s.stale("Completed",0,1800))
        self.assertFalse(s.stale("Queued",0,1799))
