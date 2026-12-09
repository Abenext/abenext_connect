import unittest
from abenext_connect.finance.master_directory import project


class MasterDirectoryTests(unittest.TestCase):
    def test_desktop_captured_and_historical(self):
        rows=[{"kind":"Account","list_id":"80000-1","name":"Cash","active":True,"account_type":"Bank","email":"private@example.test"}]
        result=project(rows,"Desktop",{"Account":1},True,"2026-12-05")[0]
        self.assertEqual(result["remote_id"],"80000-1")
        self.assertEqual(result["type"],"Bank")
        self.assertEqual(result["active"],"Active")
        self.assertNotIn("email",result)
        self.assertIn("live not verified",result["sync_status"])
        self.assertIn("Historical",project(rows,"Desktop",{"Account":1},False,"2026-12-05")[0]["sync_status"])

    def test_online_and_counts(self):
        row={"kind":"Item","id":"3","name":"Service","active":False}
        self.assertEqual(project([row],"Online",{"Item":1},True,"date")[0]["active"],"Inactive")
        with self.assertRaises(ValueError):project([row,row],"Online",{"Item":2},True,"date")
        with self.assertRaises(ValueError):project([row],"Online",{"Item":0},True,"date")
        self.assertEqual(project([],"Desktop",{"Vendor":0},True,"date"),[])
