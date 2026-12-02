import unittest
from pathlib import Path

class ScheduledExportContractTests(unittest.TestCase):
    def test_fences(self):
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        code=(root/"files/scheduled_export.py").read_text()
        for token in ('"connect.automation"','"Running"','"Interrupted - review"','extra_authorize=authorize','frappe.session.user!="Administrator"'):
            self.assertIn(token,code)
        self.assertIn("abenext_connect.files.scheduled_export.tick",(root/"hooks.py").read_text())
