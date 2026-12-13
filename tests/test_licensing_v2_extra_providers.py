import ast
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"/"communications"

class ExtraProviderV2(unittest.TestCase):
    def read(self,name):
        source=(ROOT/(name+".py")).read_text()
        ast.parse(source)
        return source
    def test_no_unmetered_360dialog_send(self):
        s=self.read("extra_send_api")
        self.assertIn('feature="connect.whatsapp.send",action="send",operation_id=row.operation_key',s)
        self.assertIn("units=1)",s)
        self.assertLess(s.index("grant=usage.reserve(**args)"),s.index("op=store.acquire"))
        self.assertLess(s.index("op=store.advance"),s.index("proof=usage.execute_reserved(grant,args,"))
        self.assertIn("before_invoke=authorize",s)
        self.assertIn("lambda:transport.send(",s)
    def test_nonce_write_inside_verified_batch(self):
        s=self.read("extra_receive_api")
        self.assertLess(s.index("def apply_verified()"),s.index("c._insert(NONCE"))
        self.assertIn("apply_verified,operation_id=",s)
        self.assertIn("duplicate=True",s)
    def test_commissioning_cannot_bypass(self):
        s=self.read("live_twilio")
        self.assertIn('licensing.require(owner,company,"connect.whatsapp","connect.chat")',s)
        self.assertIn('licensing.receive(owner,company,ch,cfg,"commissioning-import"',s)
        self.assertIn("licensing.signed_batch(",s)
