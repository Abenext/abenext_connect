import json
import unittest
import base64
import hmac
import hashlib
from abenext_connect.communications import extra_transport as t,extra_inbound as i

class ExtraProviderTests(unittest.TestCase):
    def test_send_acceptance(self):
        uid="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        configs=[
            ("360dialog WhatsApp",{"phone_id":"123456"},{"contacts":[{"wa_id":"923111234567"}],"messages":[{"id":"wamid.A"}]}),
            ("Gupshup WhatsApp",{"app_id":uid,"app_name":"app"},{"status":"submitted","messageId":uid}),
            ("Infobip WhatsApp",{"host":"test.api.infobip.com"},{"to":"923111234567","status":{"groupName":"PENDING"},"messageId":uid}),
            ("Vonage WhatsApp",{"app_id":uid,"api_key":"testkey"},{"message_uuid":uid}),
            ("Sinch WhatsApp",{"project_id":uid,"app_id":"0"+"A"*25,"region":"eu","access_key":"testkey"},{"message_id":"0"+"A"*25})]
        for provider,settings,payload in configs:
            proof=t.send(provider,"+923001234567","+923111234567","test",settings,"secret-test",lambda *args:payload)
            self.assertTrue(proof["accepted"]);self.assertFalse(proof["delivered"])
    def test_sinch_signature(self):
        raw=b'{"app_id":"test"}';stamp="1800000000";nonce="A"*26;secret="x"*32
        sig=base64.b64encode(hmac.new(secret.encode(),raw+b"."+nonce.encode()+b"."+stamp.encode(),hashlib.sha256).digest()).decode()
        headers={"x-sinch-webhook-signature-timestamp":stamp,"x-sinch-webhook-signature-nonce":nonce,
            "x-sinch-webhook-signature-algorithm":"HmacSHA256","x-sinch-webhook-signature":sig}
        self.assertEqual(i.sinch(raw,headers,secret,int(stamp))[1],nonce)
        with self.assertRaises(PermissionError):i.sinch(raw+b" ",headers,secret,int(stamp))
        with self.assertRaises(PermissionError):i.sinch(raw,headers,secret,int(stamp)+301)
    def test_basic(self):
        raw=b'{"ok":true}';secret="x"*32
        header="Basic "+base64.b64encode(("testuser:"+secret).encode()).decode()
        self.assertTrue(i.basic(raw,header,"testuser",secret)["ok"])
        with self.assertRaises(PermissionError):i.basic(raw,"bad","testuser",secret)
