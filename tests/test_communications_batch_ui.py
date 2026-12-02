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
