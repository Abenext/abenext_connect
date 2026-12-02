import unittest
from abenext_connect.communications import bot_ai_policy as p,bot_policy as b

class BotKnowledgeTests(unittest.TestCase):
    def test_local_and_central(self):
        entries=[{"question":"business hours","answer":"Monday to Friday"}]
        r=p.preview(b.DEFAULT,entries,"business hours")
        self.assertEqual(r["action"],"FAQ draft");self.assertFalse(r["ai_invoked"])
        self.assertEqual(p.preview(b.DEFAULT,entries,"unrelated")["action"],"Central AI handoff required")
        self.assertEqual(p.preview(b.DEFAULT,entries,"stop")["action"],"Opt out")
        self.assertEqual(p.preview(b.DEFAULT,entries,"business hours",True)["reply"],"")
    def test_output_validation(self):
        with self.assertRaises(ValueError):p.validate_proposed_output({"action":"draft","reply":"test","faq_ids":[9]},[0])
        self.assertTrue(p.validate_proposed_output({"action":"draft","reply":"test","faq_ids":[0]},[0])["requires_human_review"])
