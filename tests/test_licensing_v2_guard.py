"""Central guard tests without a live Frappe site."""
import ast
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class GuardTests(unittest.TestCase):
    def setUp(self):
        source=(ROOT/"licensing_v2/guard.py").read_text()
        tree=ast.parse(source)
        tree.body=[n for n in tree.body if not isinstance(n,ast.ImportFrom)]
        self.ns={}
        exec(compile(tree,"<guard>","exec"),self.ns)
    def test_read_only_and_active(self):
        d=self.ns["decision"]
        read="abenext_connect.finance.snapshot_api.snapshot_rows"
        write="abenext_connect.finance.setup_api.save_configuration"
        external="abenext_connect.finance.online_api.callback"
        for state in ("read_only","active","grace"):self.assertTrue(d(read,"GET",state,()))
        self.assertFalse(d(write,"POST","read_only",("connect.finance",)))
        self.assertTrue(d(write,"POST","active",("connect.finance",)))
        self.assertTrue(d(write,"POST","grace",("connect.finance",)))
        self.assertFalse(d(write,"POST","active",()))
        self.assertTrue(d(external,"GET","active",("connect.finance",)))
        self.assertFalse(d(external,"GET","read_only",("connect.finance",)))
        self.assertFalse(d(external,"GET","active",()))
        self.assertFalse(d(external,"POST","active",("connect.finance",)))
        self.assertTrue(d("abenext_connect.licensing_v2.api.activate","POST","read_only",()))
    def test_hooks_registered(self):
        hooks=(ROOT/"hooks.py").read_text()
        for name in ("before_request","validate","on_submit","on_cancel","on_trash","refresh_due","reconcile_tick"):
            self.assertIn(name,hooks)
