"""Exercise the real usage service with an isolated in-memory Frappe/central double.

No production credentials, network, local licensing override, or provider writes.
"""
import importlib.util
import json
import types
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch
import sys

from abenext_connect.licensing_v2 import client, operation_policy, reference

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.records={};self.clock=1000;self.grants=[];self.settles=[];self.calls=0
        self.active=True;self.offline=False;self.expire_after_commit=False
        self.installation=types.SimpleNamespace(licence_id="licence",installation_id="installation")
        def insert(obj,**kwargs):
            self.records[obj.name]=obj
        def get_doc(doctype,key=None):
            if isinstance(doctype,dict):
                obj=types.SimpleNamespace(grant_id="",reservation_id="",outcome="",units_used=0,**doctype)
                obj.insert=lambda **kw:insert(obj,**kw)
                return obj
            return self.records[key]
        def update(doctype,name,values):
            self.records[name].__dict__.update(values)
        def commit():
            if self.expire_after_commit and any(r.state=="Started" for r in self.records.values()):
                self.clock+=121;self.expire_after_commit=False
        def rows(doctype,filters,**kwargs):
            return [r for r in self.records.values() if r.state==filters.get("state")]
        frappe=types.ModuleType("frappe")
        frappe.get_doc=get_doc;frappe.get_all=rows
        frappe.db=types.SimpleNamespace(exists=lambda dt,key:key in self.records or dt=="DocType",
            set_value=update,commit=commit,rollback=lambda:None)
        def state():
            return types.SimpleNamespace(state="active" if self.active else "read_only",revocation_epoch=0),{"features":["connect.whatsapp.send"],"customer_id":"central"}
        def signed(endpoint,body):
            if endpoint=="grant":
                self.grants.append(dict(body))
                return {"grant":{"grant_id":"grant","reservation_id":"reservation","expires_at":self.clock+120}}
            self.settles.append(dict(body))
            if self.offline:raise client.ClientError("offline")
            return {"grant_id":body["grant_id"],"reservation":{"unknown":"held_for_reconciliation","used":"settled","unused":"released"}[body["outcome"]],
                    "units_charged":body.get("units_used",0)}
        service=types.SimpleNamespace(lock=lambda:nullcontext(),row=lambda:self.installation,state=state,signed=signed)
        spec=importlib.util.spec_from_file_location("abenext_connect.licensing_v2.usage_test",ROOT/"licensing_v2/usage.py")
        self.m=importlib.util.module_from_spec(spec)
        import abenext_connect.licensing_v2 as pkg
        with patch.dict(sys.modules,{"frappe":frappe}),patch.object(pkg,"service",service,create=True):
            spec.loader.exec_module(self.m)
        self.m._context=lambda *args:None
        self.m.time=types.SimpleNamespace(time=lambda:self.clock)
        def verify(doc,op,envelope):
            self.m._active(op["feature"])
            if envelope["expires_at"]<self.clock:raise client.ClientError("expired")
            return envelope
        self.m._verify=verify
        self.args=dict(customer="a"*64,company_scope="b"*64,feature="connect.whatsapp.send",action="send",
            operation_id="operation-123",payload={"digest":"frozen"},units=1)

    def record(self):
        return next(iter(self.records.values()))

    def invoke(self):
        self.calls+=1
        return "ack"

    def test_expiry_between_reserve_and_dispatch_renews_same_identity(self):
        name=self.m.reserve(**self.args)
        self.clock+=121
        self.m.begin(name,**self.args)
        self.assertEqual(self.grants[0],self.grants[1])
        self.assertEqual(self.record().state,"Started")
        with self.assertRaises(client.ClientError):self.m.reserve(**self.args)
        self.m.finish(name,"used",1)
        self.assertEqual(self.record().state,"Settled")

    def test_lost_response_holds_without_replay_and_can_reconcile_after_expiry(self):
        def lost():
            self.calls+=1
            raise TimeoutError("unknown")
        with self.assertRaises(TimeoutError):self.m.execute(**self.args,invoke=lost)
        self.assertEqual(self.record().state,"Held")
        self.active=False;self.clock+=10000
        self.m.finish(self.record().name,"used",1)
        self.assertEqual(self.record().state,"Settled")
        self.active=True
        with self.assertRaises(client.ClientError):self.m.execute(**self.args,invoke=self.invoke)
        self.assertEqual(self.calls,1)

    def test_settlement_outage_retries_only_settlement_in_read_only(self):
        self.offline=True
        self.assertEqual(self.m.execute(**self.args,invoke=self.invoke),"ack")
        self.assertEqual(self.record().state,"Settlement pending")
        self.offline=False;self.active=False
        self.m.reconcile_tick()
        self.assertEqual(self.record().state,"Settled")
        self.assertEqual(self.calls,1)
        self.assertEqual(self.settles[0],self.settles[1])

    def test_expiry_after_durable_fence_releases_known_unused(self):
        name=self.m.reserve(**self.args)
        self.expire_after_commit=True
        with self.assertRaises(client.ClientError):self.m.begin(name,**self.args)
        self.assertEqual(self.record().state,"Released")
        self.assertEqual(self.settles[-1]["outcome"],"unused")
        self.assertEqual(self.calls,0)

    def test_changed_payload_denied_before_provider(self):
        self.m.reserve(**self.args)
        with self.assertRaises(client.ClientError):
            self.m.execute(**dict(self.args,payload={"digest":"changed"}),invoke=self.invoke)
        self.assertEqual(self.calls,0)

    def test_completed_settlement_is_idempotent_without_provider_or_central_call(self):
        self.m.execute(**self.args,invoke=self.invoke)
        row=self.record()
        result=self.m.finish(row.name,"used",1)
        self.assertEqual(result["reservation"],"settled")
        self.assertEqual(len(self.settles),1)
        self.assertEqual(self.calls,1)
        with self.assertRaises(client.ClientError):self.m.finish(row.name,"unused",0)
        with self.assertRaises(client.ClientError):self.m.finish(row.name,"used",0)

    def test_crash_hold_deadline_is_grant_expiry_plus_24_hours(self):
        name=self.m.reserve(**self.args)
        self.m.begin(name,**self.args)
        expiry=int(self.record().expires_epoch)
        self.active=False
        self.clock=expiry+86400-1
        self.m.reconcile_tick()
        self.assertEqual(self.record().state,"Started")
        self.assertFalse(self.settles)
        self.clock=expiry+86400
        self.m.reconcile_tick()
        self.assertEqual(self.record().state,"Held")
        self.assertEqual(self.settles[-1]["outcome"],"unknown")
        self.assertEqual(self.calls,0)

    def test_local_authorization_loss_before_invoke_releases_unused(self):
        def deny():raise PermissionError("Consent changed")
        with self.assertRaises(PermissionError):
            self.m.execute(**self.args,invoke=self.invoke,before_invoke=deny)
        self.assertEqual(self.record().state,"Released")
        self.assertEqual(self.settles[-1]["outcome"],"unused")
        self.assertEqual(self.calls,0)

    def test_settlement_refuses_other_installation_before_mutating(self):
        name=self.m.reserve(**self.args)
        self.installation.installation_id="other-installation"
        with self.assertRaises(client.ClientError):self.m.finish(name,"unused")
        self.assertEqual(self.record().state,"Reserved")
        self.assertEqual(self.settles,[])

    def test_reserved_path_does_not_request_grant_twice(self):
        name=self.m.reserve(**self.args)
        self.assertEqual(self.m.execute_reserved(name,self.args,self.invoke),"ack")
        self.assertEqual(len(self.grants),1)
        self.assertEqual(self.calls,1)
