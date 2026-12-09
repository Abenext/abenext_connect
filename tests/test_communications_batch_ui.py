import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class CommunicationBatchUITests(unittest.TestCase):
    def test_all_five_workstreams_visible(self):
        html=(ROOT/"www/connect-communications.html").read_text()
        js=(ROOT/"public/connect/communications.js").read_text()
        for element in ("comm-email-auto-save","comm-media-configure","comm-call-prepare","comm-unified-rows","comm-license-rows"):
            self.assertIn('id="'+element+'"',html)
            self.assertIn('"'+element+'"',js)
        self.assertIn("await loadExtended()",js)
    def test_scheduler_registered(self):
        self.assertIn("abenext_connect.communications.email_schedule.tick",(ROOT/"hooks.py").read_text())

    def test_inbox_current_scope_and_conversation_filters(self):
        api=(ROOT/"communications/webhook_api.py").read_text()
        js=(ROOT/"public/connect/communications.js").read_text()
        html=(ROOT/"www/connect-communications.html").read_text()
        body=api.split("def inbox(company_scope):",1)[1].split("def mark_reviewed",1)[0]
        self.assertIn('"configuration_revision":str(cfg.modified)',body)
        self.assertIn("int(row.channel_revision)==revisions[row.channel]",body)
        self.assertIn('inboxScope===v("comm-company")',js)
        self.assertIn('g.newCount>0',js)
        for id in ("comm-inbox-channel","comm-inbox-status","comm-bot-transcript"):
            self.assertIn('id="'+id+'"',html)
        self.assertIn("while(transcript.children.length>20)",js)
