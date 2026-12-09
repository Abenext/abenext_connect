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


    def test_received_email_candidate_metadata_only(self):
        row={"name":"COMM-001","email_account":"A","sent_or_received":"Received",
             "communication_medium":"Email","communication_type":"Communication","message_id":"m1",
             "sender":"a@example.test","subject":"Test","text_content":"Private body","creation":"2026-12-09"}
        self.assertEqual(e.candidate(row,"A"),{"name":"COMM-001","sender":"a@example.test","subject":"Test","received_at":"2026-12-09"})
        for account,record in (("B",row),("A",dict(row,sent_or_received="Sent")),("A",dict(row,text_content=""))):
            with self.assertRaises(ValueError):e.candidate(record,account)

    def test_email_picker_retains_scope_and_grants(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        api=(root/"communications/email_api.py").read_text()
        js=(root/"public/connect/communications.js").read_text()
        html=(root/"www/connect-communications.html").read_text()
        body=api.split("def received_candidates(",1)[1].split("def import_received(",1)[0]
        self.assertIn("probe._admin()",body)
        self.assertIn('entitlements.require_scoped("connect.mail"',body)
        self.assertIn('entitlements.require_scoped("connect.chat"',body)
        self.assertIn('"email_account":ch.email_account',body)
        self.assertIn("limit_page_length=50",body)
        self.assertIn('option.disabled=row.status!=="Ready to import"',js)
        self.assertIn('id="comm-email-list"',html)
