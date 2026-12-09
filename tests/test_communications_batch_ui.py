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


    def test_engage_status_is_site_level_and_no_dispatch(self):
        api=(ROOT/"communications/call_handoff.py").read_text()
        js=(ROOT/"public/connect/communications.js").read_text()
        html=(ROOT/"www/connect-communications.html").read_text()
        self.assertIn('state.get("revision")==saved["revision"]',api)
        self.assertIn('"customer_call_mapping":False,"dial_enabled":False',api)
        body=api.split("def cancel(",1)[1].split("def history(",1)[0]
        self.assertIn("api._bound(row,company_scope)",body)
        self.assertIn('"status","Cancelled"',body)
        self.assertIn('"carrier_call_changed":False',body)
        self.assertNotIn("start_call(",api)
        self.assertIn('id="comm-engage-checks"',html)
        self.assertIn('confirmation:"CANCEL_LOCAL_CALL_HANDOFF"',js)


    def test_engage_link_requires_exact_peer_and_scoped_gate(self):
        api=(ROOT/"communications/call_handoff.py").read_text()
        js=(ROOT/"public/connect/communications.js").read_text()
        self.assertIn('entitlements.scoped_available("connect.voice",owner.name,company.name)',api)
        self.assertIn('hmac.compare_digest(record["peer_hash"],digest)',api)
        self.assertIn('record["state"]!="terminal"',api)
        self.assertIn('created<prepared',api)
        self.assertIn('if prior and prior!=row.name:',api)
        self.assertIn('ledger.artifact(row.engage_request,"summary")',api)
        self.assertIn('row.call_history_available',js)
        self.assertNotIn("start_call(",api)
