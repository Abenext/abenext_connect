"""Smoke-check logic tests. A real disposable Bench must still run the report."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch
from abenext_connect.licensing_v2 import staging
from release.bench_adapter import BenchAdapter

class StagingSmoke(unittest.TestCase):
    def setUp(self):
        self.frappe=types.ModuleType("frappe")
        self.frappe.local=types.SimpleNamespace(site="connect-test-smoke.local")
        self.frappe.db=types.SimpleNamespace(exists=lambda *args:True,has_column=lambda *args:True,count=lambda *args:0)
        self.frappe.get_meta=lambda name:types.SimpleNamespace(permissions=[],get_field=lambda field:types.SimpleNamespace(fieldtype="Password"))
        hooks={"before_request":["abenext_connect.licensing_v2.guard.before_request"],
               "doc_events":{"*":{e:[staging.EVENT] for e in ("validate","on_submit","on_cancel","on_trash")}},
               "scheduler_events":{"cron":{"*/15 * * * *":list(staging.SCHEDULER)}}}
        self.frappe.get_hooks=lambda key:hooks[key]
        self.row=types.SimpleNamespace(installation_id="e58c62be-bf2a-482d-bef1-c6f5a11d2a12",licence_id="",entitlement_json="",keys_json="")
        self.service=types.SimpleNamespace(row=lambda:self.row,state=lambda:(types.SimpleNamespace(state="read_only",reason="no_entitlement"),None))
        self.guard=types.SimpleNamespace(allowed=lambda feature:False,
            decision=lambda name,method,*args:method=="GET",
            generic_document_denied=lambda path,*args:"Licence" in path)
    def report(self):
        import abenext_connect.licensing_v2 as pkg
        with patch.dict(sys.modules,{"frappe":self.frappe}),patch.object(pkg,"service",self.service,create=True),patch.object(pkg,"guard",self.guard,create=True):
            return staging.report()
    def test_fresh_report_and_missing_column(self):
        r=self.report()
        self.assertTrue(r["passed"])
        self.assertFalse(r["production_ready"])
        self.frappe.db.has_column=lambda dt,f:f!="signing_secret"
        self.assertFalse(self.report()["passed"])
    def test_non_staging_refused(self):
        self.frappe.local.site="abenext.com"
        with self.assertRaises(PermissionError):self.report()
    def test_existing_activation_not_fresh(self):
        self.row.licence_id="existing"
        self.assertFalse(self.report()["passed"])
    def test_bench_adapter_requires_licence_smoke(self):
        adapter=object.__new__(BenchAdapter)
        adapter.commit="a"*40
        adapter.check_source=lambda:None
        adapter.installed=lambda:["abenext_connect"]
        responses=iter(['{"installed":true,"doc_types":61,"missing_doc_types":[],"missing_metadata_fields":[],"verification_flags_set":[],"central_default_denies":true}',
                        '{"passed":false,"production_ready":false,"activation_attempted":false,"external_operations_attempted":false}'])
        adapter.site_command=lambda *args:next(responses)
        self.assertFalse(adapter.smoke_check(adapter.commit))
