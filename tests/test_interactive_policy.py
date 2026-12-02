import unittest
from abenext_connect.communications import interactive_policy as p

class InteractiveTests(unittest.TestCase):
    def test_buttons(self):
        r=p.buttons("+12025550101","Help",[{"id":"1","title":"Documents"}])
        self.assertEqual(r["interactive"]["action"]["buttons"][0]["reply"]["id"],"1")
        with self.assertRaises(ValueError):p.buttons("+12025550101","Help",[{"id":"1","title":"A"}]*2)
    def test_approved(self):
        row={"id":"123456","name":"notice","language":"en_US","status":"APPROVED","category":"UTILITY","components":[{"type":"BODY","text":"Your document is ready."}]}
        proof=p.approved({"data":[row]},"notice","en_US")
        self.assertEqual(p.template("+12025550101",proof)["template"]["name"],"notice")
        for change in ({"status":"PENDING"},{"category":"MARKETING"},{"components":[{"type":"BODY","text":"Hello {{1}}"}]}):
            with self.assertRaises(ValueError):p.approved({"data":[{**row,**change}]},"notice","en_US")
