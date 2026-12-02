import unittest
from abenext_connect.finance import registration_policy as p
from abenext_connect.finance.desktop_probe_protocol import qwc,safe_xml

class RegistrationTests(unittest.TestCase):
    def test_stable_qwc_identity(self):
        owner,file=p.ids("example.test","company-1")
        self.assertEqual((owner,file),p.ids("example.test","company-1"))
        self.assertNotEqual(file,p.ids("example.test","company-2")[1])
        root=safe_xml(qwc("https://example.test","a"*32,owner,file,"Connect",interval_minutes=p.interval("Hourly")))
        self.assertEqual(root.findtext("IsReadOnly"),"true")
        self.assertEqual(root.findtext("Scheduler/RunEveryNMinutes"),"60")
        self.assertNotIn("Password",[child.tag for child in root])
    def test_due(self):
        self.assertTrue(p.due(0,"Manual",60))
        self.assertFalse(p.due(20,"Manual",60))
        self.assertFalse(p.due(100,"Hourly",3599))
        with self.assertRaises(ValueError):p.interval("Daily")
    def test_activation(self):
        self.assertFalse(p.permitted(True,True,False,True))
        self.assertFalse(p.permitted(True,False,True,True))
        self.assertFalse(p.permitted(True,True,True,False))
