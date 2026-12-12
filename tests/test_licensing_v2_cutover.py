import ast
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class CutoverTests(unittest.TestCase):
    def test_read_only_local_accounting_views(self):
        tree=ast.parse((ROOT/"licensing_v2/guard.py").read_text())
        tree.body=[n for n in tree.body if not isinstance(n,ast.ImportFrom)]
        env={}
        exec(compile(tree,"<guard>","exec"),env)
        decide=env["decision"]
        for name in ("finance.statement_check_api.history","finance.transaction_check_api.available",
                     "intelligence.copy_api.resolve","intelligence.assist_api.readiness","setup_progress.status"):
            self.assertTrue(decide("abenext_connect."+name,"GET","read_only",()))
        self.assertTrue(decide("abenext_connect.intelligence.master_lookup.exact_items","POST","read_only",()))
        self.assertFalse(decide("abenext_connect.intelligence.copy_api.copy_file","POST","read_only",("connect.documents",)))
        self.assertFalse(decide("abenext_connect.finance.online_export_api.dispatch_production","POST","read_only",("connect.finance",)))
        self.assertTrue(decide("abenext_connect.finance.online_export_api.dispatch_production","POST","active",("connect.finance",)))
    def test_compatibility_adapter_delegates(self):
        source=(ROOT/"entitlements.py").read_text()
        self.assertIn("UnconfiguredEntitlements = CentralEntitlements",source)
        self.assertIn("return guard.scoped_available(feature_id,customer,company_scope)",source)
        self.assertIn("guard.require_scope(feature_id,customer,company_scope)",source)
