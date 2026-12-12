import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class PostingLicensingTests(unittest.TestCase):
    def test_exact_wire_and_stable_operation(self):
        calls=[]
        pkg=types.ModuleType("abenext_connect.licensing_v2")
        pkg.usage=types.SimpleNamespace(reserve=lambda **kw:calls.append(("reserve",kw)) or "journal",
            begin=lambda name,**kw:calls.append(("begin",name,kw)),
            finish=lambda name,outcome,units:calls.append(("finish",name,outcome,units)))
        spec=importlib.util.spec_from_file_location("posting_test",ROOT/"finance/posting_licensing.py")
        m=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{"abenext_connect.licensing_v2":pkg}):spec.loader.exec_module(m)
        kwargs=dict(customer="customer",company_scope="company",operation_id="a"*64,
            provider="Desktop",configuration="cfg",revision="rev",generation="gen",
            review_digest="review",wire=b"approved XML",environment="Sandbox",mapping="mapping")
        args=m.arguments(**kwargs)
        self.assertEqual(args["operation_id"],"a"*64)
        self.assertEqual(args["action"],"sync")
        self.assertNotIn("wire",args["payload"])
        self.assertNotEqual(args["payload"]["wire_digest"],m.arguments(**dict(kwargs,wire=b"changed"))["payload"]["wire_digest"])
        name=m.reserve(args);m.begin(name,args);m.settle(name,"unknown")
        self.assertEqual([x[0] for x in calls],["reserve","begin","finish"])
        self.assertEqual(calls[-1],("finish","journal","unknown",0))
    def test_provider_write_fences(self):
        s=(ROOT/"finance/desktop_write_session.py").read_text()
        self.assertIn('_context(state["plan"],production=state.get("production") is True)',s)
        self.assertLess(s.index('posting.begin(state["licence_post"],grant_args)'),s.index('return candidate["xml"]'))
        self.assertIn('read_licensing.authorize_query(state,state["ticket"],xml)',s)
        self.assertIn('posting.settle(state.pop("licence_post",None),"unknown")',s)
        self.assertIn('posting.settle(state.pop("licence_post",None),"used")',s)
        s=(ROOT/"finance/online_export_api.py").read_text()
        self.assertLess(s.index('posting.begin(transfer["grant"],grant_args)'),s.index('return online_write.create'))
        self.assertIn('purpose="posting_readback"',s)
        self.assertIn('posting.settle(transfer["grant"],"used" if transfer["verified"] else "unknown")',s)
