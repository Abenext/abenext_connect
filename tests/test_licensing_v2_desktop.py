"""Pure/source regression coverage; live QBWC testing remains a release gate."""
import ast
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class DesktopLicenceTests(unittest.TestCase):
    def test_single_shared_query_fence(self):
        source=(ROOT/"finance/desktop_probe.py").read_text()
        ast.parse(source)
        wrapper=source.split("def _callback(",1)[1].split("def _callback_locked(",1)[0]
        self.assertIn("licensing.authorize_query(state,ticket,xml)",wrapper)
        self.assertIn("Previous QuickBooks request requires reconciliation",wrapper)
        self.assertIn("licensing.pending_matches(state)",wrapper)
        self.assertIn('licensing.settle_pending(state,"unknown")',wrapper)
        self.assertLess(wrapper.index("licensing.authorize_query"),wrapper.index("return xml",wrapper.index("licensing.authorize_query")))
        self.assertIn('state.get("mode")=="desktop_test_write"',wrapper)
    def test_fixed_query_and_durable_grant_before_return(self):
        source=(ROOT/"finance/desktop_licensing.py").read_text()
        ast.parse(source)
        self.assertIn("protocol.require_query_only(xml)",source)
        self.assertIn('action="sync"',source)
        self.assertLess(source.index("usage.reserve(**args)"),source.index("usage.begin(name,**args)"))
        self.assertLess(source.index("usage.begin(name,**args)"),source.index('state["licence_query"]'))
        self.assertIn('usage.finish(pending["journal"],outcome,0)',source)
    def test_schedule_and_registration_require_central_state(self):
        schedule=(ROOT/"finance/desktop_schedule.py").read_text()
        registration=(ROOT/"finance/desktop_registration.py").read_text()
        self.assertIn('guard.allowed("connect.automation")',schedule)
        self.assertIn("licensing.configuration_available(row.configuration,row.config_revision)",schedule)
        self.assertIn('guard.scoped_available("connect.finance",row.customer,row.company_scope)',registration)
        self.assertIn('return _operator() and guard.allowed("connect.finance")',registration)

    def test_cancel_and_automatic_registration(self):
        probe=(ROOT/"finance/desktop_probe.py").read_text()
        cancel=probe.split("def _clear_active(",1)[1].split("@frappe.whitelist",1)[0]
        self.assertIn('licensing.settle_pending(state,"unknown")',cancel)
        registration=(ROOT/"finance/desktop_registration.py").read_text()
        self.assertIn('row.frequency=="Manual" or guard.allowed("connect.automation")',registration)
        guard=(ROOT/"licensing_v2/guard.py").read_text()
        self.assertIn('if method in DESKTOP_CANCEL:return http_method=="POST"',guard)
