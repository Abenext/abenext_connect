import unittest
import hashlib
import hmac
import json
from urllib.parse import urlencode
from abenext_connect.communications import webhook_policy as p

class WebhookPolicyTests(unittest.TestCase):
    secret="a"*32
    def payload(self):
        return {"object":"whatsapp_business_account","entry":[{"id":"123456","changes":[{"field":"messages","value":{
            "messaging_product":"whatsapp","metadata":{"phone_number_id":"654321"},
            "messages":[{"id":"wamid.ABC=","from":"923001234567","type":"text","text":{"body":"Line one\nLine two"}}]}}]}]}
    def signed(self,body):
        raw=json.dumps(body).encode()
        return raw,"sha256="+hmac.new(self.secret.encode(),raw,hashlib.sha256).hexdigest()
    def test_meta(self):
        raw,sig=self.signed(self.payload())
        self.assertEqual(p.meta(raw,sig,self.secret,"123456","654321")[0]["sender_address"],"+923001234567")
        with self.assertRaises(PermissionError):p.meta(raw+b" ",sig,self.secret,"123456","654321")
        with self.assertRaises(PermissionError):p.meta(raw,sig,self.secret,"123456","000000")
    def test_challenge(self):
        digest=p.verification_digest(self.secret)
        self.assertEqual(p.challenge("subscribe",self.secret,"1234",digest),"1234")
        with self.assertRaises(PermissionError):p.challenge("subscribe","b"*32,"1234",digest)
    def test_twilio_all_fields(self):
        account="AC"+"a"*32
        data={"AccountSid":account,"From":"whatsapp:+923001234567","To":"whatsapp:+923111234567","MessageSid":"SM"+"b"*32,"NumMedia":"0","Body":"Sample","FutureField":"present"}
        raw=urlencode(data).encode()
        class Validator:
            def __init__(self,secret):pass
            def validate(self,url,params,signature):
                return url=="https://example.test/callback?channel=abc" and params.get("FutureField")=="present" and signature=="test"
        args=(raw,"test",self.secret,"https://example.test/callback?channel=abc",account,"+923111234567")
        self.assertEqual(p.twilio(*args,validator_factory=Validator)[0]["message_text"],"Sample")
        with self.assertRaises(PermissionError):p.twilio(*args[:-1],"+923222222222",validator_factory=Validator)
        with self.assertRaises(ValueError):p.twilio(raw+b"&Body=other",*args[1:],validator_factory=Validator)
