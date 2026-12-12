"""Source regression coverage; no live messages or credentials."""
import ast
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class CommunicationsV2(unittest.TestCase):
    def source(self,module):
        value=(ROOT/(module+".py")).read_text()
        ast.parse(value)
        return value
    def test_signed_inbound_only_and_exact_replay(self):
        source=self.source("communications/webhook_api")
        self.assertLess(source.index("messages=policy.meta("),source.index("licensing.signed_batch("))
        self.assertLess(source.index("messages=policy.twilio("),source.index("licensing.signed_batch("))
        helper=self.source("communications/licensing")
        self.assertIn('feature="connect.whatsapp",action="receive"',helper)
        self.assertIn("usage.completed_used(**args)",helper)
        usage=self.source("licensing_v2/usage")
        self.assertIn('record.outcome=="used"',usage)
    def test_send_and_media(self):
        send=self.source("communications/send_api")
        self.assertIn('"connect.whatsapp.send"',send)
        self.assertIn("units=1,invoke=invoke",send)
        for purpose in ("reply-preflight","reply-readback","delivery-status"):
            self.assertIn('"'+purpose+'"',send)
        media=self.source("communications/media_api")
        self.assertIn('c.rules.key("whatsapp-media-download-v2",row.name)',media)
        self.assertIn("scan_original(raw",media)
    def test_local_email_and_scheduled_grant(self):
        email=self.source("communications/email_api")
        self.assertNotIn("usage.execute",email)
        self.assertIn('guard.require_scope("connect.mail"',email)
        schedule=self.source("communications/email_schedule")
        self.assertIn('action="schedule"',schedule)
        self.assertIn("usage.execute(**args",schedule)
        self.assertIn("usage.completed_used(**args)",schedule)
