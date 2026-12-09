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

    def test_action_eligibility(self):
        from abenext_connect.finance.master_directory import proposal_kind
        self.assertEqual(proposal_kind({"kind":"Customer","name":"Example","active":True},"Desktop"),"Customer")
        self.assertEqual(proposal_kind({"kind":"Account","name":"Parent:Child","active":True},"Desktop"),"")
        self.assertEqual(proposal_kind({"kind":"Item","name":"Service","active":True,"subtype":"ItemService"},"Desktop"),"")
        self.assertEqual(proposal_kind({"kind":"Item","name":"Service","active":True,"type":"Service"},"Online"),"ItemService")

    def test_list_first_navigation(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        template=(root/"www/connect-masters.html").read_text()
        self.assertIn('id="master-directory" hidden',template)
        directory=(root/"public/connect/master-directory.js").read_text()
        self.assertNotIn("configs.length===1",directory)
        self.assertIn("company.connectShowDetail?.(selected)",directory)
        shared=(root/"public/connect/record-directory.js").read_text()
        self.assertIn('directory("md-company",{title:"Master Data"',shared)
