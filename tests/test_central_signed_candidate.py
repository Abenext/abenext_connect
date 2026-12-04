import base64
import unittest
from abenext_connect import central_signed_candidate as signed, central_contract_candidate as contract
try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
except ImportError:
    Ed25519PrivateKey = None

@unittest.skipIf(Ed25519PrivateKey is None, "Optional candidate crypto dependency unavailable")
class SignedCandidateTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.trust = {"candidate": self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)}
        self.request = contract.request("a"*64,"b"*64,"c"*64,"server-customer",
                                        "connect.whatsapp","send","d"*64,"e"*64)
        self.grant = {**self.request,"decision":"allow","issued_at":1000,"expires_at":1100,
                      "grant_id":"f"*64,"reservation_id":"1"*64,"revocation_epoch":4}
    def envelope(self, grant):
        return {"key_id":"candidate","grant":grant,
                "signature":base64.b64encode(self.key.sign(signed.canonical(grant))).decode("ascii")}
    def test_valid_signature_does_not_authorize_runtime(self):
        proof = signed.verify(self.request,self.envelope(self.grant),self.trust,1050,minimum_revocation_epoch=4)
        self.assertTrue(proof["signature_verified"])
        self.assertFalse(proof["runtime_authorization"])
    def test_tampered_signature_or_scope(self):
        env = self.envelope(self.grant)
        env["grant"] = {**self.grant,"company_scope":"9"*64}
        with self.assertRaises(ValueError):
            signed.verify(self.request,env,self.trust,1050,minimum_revocation_epoch=4)
        with self.assertRaises(ValueError):
            signed.verify(self.request,self.envelope(env["grant"]),self.trust,1050,minimum_revocation_epoch=4)
    def test_revocation_expiry_and_unknown_key(self):
        env = self.envelope(self.grant)
        for trust,now,epoch in [(self.trust,1100,4),(self.trust,1050,5),({},1050,4)]:
            with self.assertRaises(ValueError):
                signed.verify(self.request,env,trust,now,minimum_revocation_epoch=epoch)
