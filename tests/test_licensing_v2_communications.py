"""Source regression coverage; no live messages or credentials."""
import ast
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class CommunicationsV2(unittest.TestCase):
    def source(self,module):
        value=(ROOT/(module+".py")).read_text()
        ast.parse(value)
        return value
    def test_signed_inbound_only_and_exact_replay(self):
        source=self.source("communications/webhook_api")
        self.assertLess(source.index("messages=policy.meta("),source.index("licensing.signed_batch("))
        self.assertLess(source.index("messages=policy.twilio("),source.index("licensing.signed_batch("))
        helper=self.source("communications/licensing")
        self.assertIn('feature="connect.whatsapp",action="receive"',helper)
        self.assertIn("usage.completed_used(**args)",helper)
        usage=self.source("licensing_v2/usage")
        self.assertIn('record.outcome=="used"',usage)
    def test_send_and_media(self):
        send=self.source("communications/send_api")
        self.assertIn('"connect.whatsapp.send"',send)
        self.assertIn('feature="connect.whatsapp.send",action="send",operation_id=row.operation_key',send)
        self.assertIn("units=1)",send)
        self.assertIn('reservation["name"]=licensed_usage.reserve(**args)',send)
        self.assertIn('licensed_usage.execute_reserved(reservation["name"],args,invoke,before_invoke=authorize)',send)
        self.assertIn("preflight=preflight,reserve=reserve_send",send)
        self.assertLess(send.index("reserve_send()",send.index('if ch.provider!="Meta WhatsApp"')),send.index("op=store.acquire"))
        usage=self.source("licensing_v2/usage")
        start=usage.index("def execute_reserved(")
        self.assertLess(usage.index("before_invoke()",start),usage.index("verify_started(name,**args)",start))
        self.assertLess(usage.index("verify_started(name,**args)",start),usage.index("result=invoke()",start))
        for purpose in ("reply-preflight","reply-readback","delivery-status"):
            self.assertIn('"'+purpose+'"',send)
        media=self.source("communications/media_api")
        self.assertIn('c.rules.key("whatsapp-media-download-v2",row.name)',media)
        self.assertIn("scan_original(raw",media)
    def test_local_email_and_scheduled_grant(self):
        email=self.source("communications/email_api")
        self.assertNotIn("usage.execute",email)
        self.assertIn('guard.require_scope("connect.mail"',email)
        schedule=self.source("communications/email_schedule")
        self.assertIn('action="schedule"',schedule)
        self.assertIn("usage.execute(**args",schedule)
        self.assertIn("usage.completed_used(**args)",schedule)

    def test_batch_identity_is_order_independent(self):
        import types
        module=ast.parse(self.source("communications/licensing"))
        body=[node for node in module.body if isinstance(node,ast.FunctionDef) and node.name=="signed_batch"]
        calls=[]
        import hashlib,json
        fingerprint=lambda value:hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
        def key(*parts):return fingerprint(parts)
        def receive(*args,**kwargs):calls.append(kwargs["operation_id"])
        env={"fingerprint":fingerprint,"c":types.SimpleNamespace(rules=types.SimpleNamespace(key=key)),"receive":receive}
        exec(compile(ast.Module(body=body,type_ignores=[]),"<signed_batch>","exec"),env)
        channel=types.SimpleNamespace(name="channel",revision=1)
        cfg=types.SimpleNamespace(modified="revision")
        a,b={"event":"a"},{"event":"b"}
        for events in ([a,b],[b,a,a],[a]):
            env["signed_batch"](None,None,channel,cfg,2,events,lambda:None)
        self.assertEqual(calls[0],calls[1])
        self.assertNotEqual(calls[0],calls[2])
