import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


class OnlineLicensingLookupTests(unittest.TestCase):
    def test_provider_lookup_is_delegated_to_central_usage(self):
        calls=[]
        def execute(**kwargs):
            calls.append(kwargs)
            return kwargs["invoke"]()
        pkg=types.ModuleType("abenext_connect.licensing_v2")
        pkg.usage=types.SimpleNamespace(execute=execute)
        path=Path(__file__).resolve().parents[1]/"abenext_connect/finance/online_licensing.py"
        spec=importlib.util.spec_from_file_location("lookup_test",path)
        mod=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{"abenext_connect.licensing_v2":pkg}):
            spec.loader.exec_module(mod)
        conn=types.SimpleNamespace(realm_id="realm",environment="Sandbox",connection_generation="gen")
        result=mod.lookup(customer="customer",company_scope="scope",connection=conn,
                          purpose="test",details={"revision":1},invoke=lambda:42)
        self.assertEqual(result,42)
        self.assertEqual(calls[0]["feature"],"connect.finance")
        self.assertEqual(calls[0]["action"],"sync")
        self.assertEqual(calls[0]["payload"]["generation"],"gen")
        with patch.object(pkg.usage,"execute",lambda **kw: (_ for _ in ()).throw(PermissionError("denied"))):
            with self.assertRaises(PermissionError):
                mod.lookup(customer="customer",company_scope="scope",connection=conn,
                           purpose="test",details={},invoke=lambda:self.fail("provider invoked"))
