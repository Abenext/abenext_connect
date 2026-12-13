"""Exercise the actual Connect client against pinned official signed fixtures.

The official fixtures use Engage identity/test keys. The reference verifier
may use those keys in tests; Connect production client must reject them.
"""
import json
import unittest
from pathlib import Path
from abenext_connect.licensing_v2 import client,reference as ref

ROOT=Path(__file__).parent/"contract_v2"/"fixtures"


def fixture(name):
    return json.loads((ROOT/(name+".json")).read_text(encoding="utf-8"))


class SignedFixtureTests(unittest.TestCase):
    def setUp(self):
        self.k=fixture("test-keys")
        self.keys={self.k["kid"]:self.k["public_key"]}
        self.now=self.k["fixed_now"]
        self.ent=fixture("entitlement-response")["entitlement"]
        p=self.ent["payload"]
        self.me=ref.Installation(p["product"],p["site_domain"],p["installation_id"])

    def test_official_entitlement_signature_and_offline_state(self):
        self.assertEqual(ref.evaluate_entitlement(self.ent,self.keys,self.me,now=self.now).state,"active")
        self.assertEqual(ref.evaluate_entitlement(self.ent,self.keys,self.me,now=self.now+7*86400+1).reason,"entitlement_stale")
        self.assertEqual(ref.evaluate_entitlement(self.ent,self.keys,self.me,now=self.now-3600,last_seen_issued_at=self.now).reason,"clock_invalid")

    def test_official_request_hmac(self):
        for name in ("entitlement-request","grant-request","settle-request"):
            f=fixture(name)
            raw,headers=ref.signed_request(json.loads(f["raw_body"]),f["headers"]["X-Abenext-Licence"],self.k["hmac_secret"])
            self.assertEqual(raw.decode(),f["raw_body"])
            self.assertEqual(headers,f["headers"])

    def test_official_grant_and_tamper(self):
        g=fixture("grant-response")["grant"];p=g["payload"]
        kwargs=dict(feature=p["feature"],action=p["action"],operation_id=p["operation_id"],scope=p["scope_digest"],payload=p["payload_digest"],current_epoch=p["revocation_epoch"])
        self.assertEqual(ref.check_grant(g,self.keys,self.me,now=self.now,**kwargs)["units"],300)
        for bad,now,args in ((fixture("grant-tampered")["grant"],self.now,kwargs),(g,p["expires_at"]+1,kwargs),(g,self.now,{**kwargs,"current_epoch":p["revocation_epoch"]+1})):
            with self.assertRaises(ref.LicenceCheckError):ref.check_grant(bad,self.keys,self.me,now=now,**args)

    def test_connect_rejects_test_key_and_engage_identity(self):
        with self.assertRaises(client.ClientError):
            client.trusted_keys(fixture("keys-response")["keys"])
        connect=ref.Installation("abenext_connect",self.me.site_domain,self.me.installation_id)
        self.assertEqual(ref.evaluate_entitlement(self.ent,self.keys,connect,now=self.now).state,"read_only")
        state,p=client.offline(self.ent,self.keys,connect,self.ent["payload"]["licence_id"],now=self.now)
        self.assertEqual(state.state,"read_only")
        self.assertIsNone(p)

    def test_missing_entitlement(self):
        connect=ref.Installation("abenext_connect",self.me.site_domain,self.me.installation_id)
        self.assertEqual(client.offline(None,{},connect,"",now=self.now)[0].state,"read_only")


class TransportTests(unittest.TestCase):
    def response(self,status=200,chunks=None):
        from unittest.mock import MagicMock
        r=MagicMock()
        r.status_code=status
        r.ok=status==200
        r.iter_content.return_value=iter(chunks if chunks is not None else [json.dumps({"message":fixture("keys-response")}).encode()])
        r.__enter__.return_value=r
        return r

    def test_fixed_https_and_no_environment_credentials(self):
        from unittest.mock import patch,MagicMock
        session=MagicMock()
        session.__enter__.return_value=session
        session.request.return_value=self.response()
        with patch("requests.Session",return_value=session):
            result=client.request("keys")
        self.assertEqual(result,fixture("keys-response"))
        self.assertIs(session.trust_env,False)
        args,kwargs=session.request.call_args
        self.assertEqual(args,("GET",client.BASE+"keys"))
        self.assertIs(kwargs["verify"],True)
        self.assertIs(kwargs["allow_redirects"],False)
        self.assertEqual(kwargs["timeout"],(5,15))

    def test_redirect_and_large_body_refused(self):
        from unittest.mock import patch,MagicMock
        for response in (self.response(status=302),self.response(chunks=[b"x"*(256*1024+1)])):
            session=MagicMock()
            session.__enter__.return_value=session
            session.request.return_value=response
            with patch("requests.Session",return_value=session):
                with self.assertRaises(client.ClientError):client.request("keys")
            self.assertEqual(session.request.call_count,1)

    def test_slow_body_rejected(self):
        from unittest.mock import patch,MagicMock
        session=MagicMock()
        session.__enter__.return_value=session
        session.request.return_value=self.response()
        with patch("requests.Session",return_value=session),patch.object(client.time,"monotonic",side_effect=[0,36]):
            with self.assertRaisesRegex(client.ClientError,"deadline"):client.request("keys")
