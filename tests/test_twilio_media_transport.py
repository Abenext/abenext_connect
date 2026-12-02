import json
import unittest
from abenext_connect.communications import twilio_transport as t

class TwilioTransportTests(unittest.TestCase):
    account="AC"+"a"*32
    msg="SM"+"b"*32
    media="ME"+"c"*32
    key="SK"+"d"*32
    recipient="+923111234567"
    sender="+923001234567"
    def test_download(self):
        path=t.message_path(self.account,self.msg)+"/Media/"+self.media
        params={"NumMedia":"1","MessageSid":self.msg,"From":t.address(self.sender),"To":t.address(self.recipient),
                "MediaUrl0":path,"MediaContentType0":"application/pdf"}
        receipt=t.references(params,self.account,self.recipient)[0]
        def fake(method,url,key,secret,limit,data=None):
            if url==path:return b"%PDF-test","application/pdf"
            if url==path+".json":return json.dumps({"account_sid":self.account,"parent_sid":self.msg,"sid":self.media,"content_type":"application/pdf"}).encode(),"application/json"
            return json.dumps({"account_sid":self.account,"sid":self.msg,"direction":"inbound","from":t.address(self.sender),"to":t.address(self.recipient)}).encode(),"application/json"
        self.assertEqual(t.download(receipt,self.account,self.recipient,self.key,"test",fake)[2],b"%PDF-test")
        params["MediaUrl0"]="https://example.test/anything"
        with self.assertRaises(ValueError):t.references(params,self.account,self.recipient)
    def test_outbound_readback(self):
        fields={"From":t.address(self.recipient),"To":t.address(self.sender),"Body":"test"}
        def fake(method,url,key,secret,limit,data=None):
            if method=="POST":return json.dumps({"sid":self.msg}).encode(),"application/json"
            return json.dumps({"account_sid":self.account,"sid":self.msg,"direction":"outbound-api","from":fields["From"],"to":fields["To"],"body":"test","status":"queued"}).encode(),"application/json"
        self.assertEqual(t.send(self.account,fields,self.key,"test",fake),self.msg)
        self.assertFalse(t.verify_send(self.account,self.msg,fields,self.key,"test",fake)["delivered"])
