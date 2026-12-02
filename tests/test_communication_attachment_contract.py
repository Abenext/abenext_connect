import json
import unittest
from pathlib import Path
from abenext_connect.sync.reconcile import Scope

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class AttachmentContractTests(unittest.TestCase):
    def test_reply_journal_scope_matches_schema(self):
        self.assertEqual(Scope("customer","whatsapp_reply","channel","Message","original").integration,"whatsapp_reply")
        schema=json.loads((ROOT/"abenext_connect/doctype/abenext_connect_sync_operation/abenext_connect_sync_operation.json").read_text())
        self.assertIn("whatsapp_reply",next(f for f in schema["fields"] if f["fieldname"]=="integration")["options"].splitlines())
    def test_private_record_schemas(self):
        for slug in ("abenext_connect_communication_attachment","abenext_connect_delivery_plan"):
            schema=json.loads((ROOT/"abenext_connect/doctype"/slug/(slug+".json")).read_text())
            self.assertEqual(schema["permissions"],[])
            self.assertIn("company_scope",schema["field_order"])
