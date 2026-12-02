import unittest
from abenext_connect.communications import reply_policy as r, email_policy as e

class ReplyEmailTests(unittest.TestCase):
    def test_reply(self):
        self.assertEqual(r.prepare("+923001234567","Reply","Consent record 1",True)["recipient"],"+923001234567")
        for consent in (False,"true",1):
            with self.assertRaises(ValueError):r.prepare("+923001234567","Reply","Consent record 1",consent)
        self.assertFalse(r.service_window(None,100000))
        self.assertTrue(r.service_window(100000,100001))
        self.assertFalse(r.service_window(100000,186400))
    def test_email(self):
        row={"email_account":"A","sent_or_received":"Received","communication_medium":"Email","communication_type":"Communication","message_id":"m1","sender":"a@example.test","subject":"Test","text_content":"Hello","content":"<html>ignored</html>"}
        self.assertEqual(e.evidence(row,"A")["body"],"Hello")
        with self.assertRaises(ValueError):e.evidence(row,"B")
        row["text_content"]=""
        with self.assertRaises(ValueError):e.evidence(row,"A")
