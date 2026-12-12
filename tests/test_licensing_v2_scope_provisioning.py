import ast
import unittest
from pathlib import Path
from types import SimpleNamespace
from abenext_connect.licensing_v2.reference import scope_digest
ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class ProvisioningTests(unittest.TestCase):
    def test_read_only_rpc_and_redacted_response(self):
        tree=ast.parse((ROOT/"licensing_v2/api.py").read_text())
        node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="scope_provisioning")
        source=ast.unparse(node)
        self.assertIn("_admin()",source)
        self.assertIn("scope_digest('company', company.name)",source)
        self.assertNotIn("service.signed(",source)
        self.assertNotIn("signing_secret",source)
        self.assertNotIn("frappe.db.",source)
        self.assertEqual(len(scope_digest("company","a"*64)),64)
        self.assertIn('"scope_provisioning"',(ROOT/"licensing_v2/guard.py").read_text())
