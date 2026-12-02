import unittest
from abenext_connect.communications import provider_requests as p,meta_send

class ProviderRequestTests(unittest.TestCase):
    def test_all_seven(self):
        number="+923001234567";to="+923111234567"
        configs=[
            ("Meta WhatsApp","123456",{"graph_version":"v24.0"},"graph.facebook.com"),
            ("Twilio WhatsApp",number,{"account_sid":"AC"+"a"*32},"api.twilio.com"),
            ("360dialog WhatsApp",number,{},"waba-v2.360dialog.io"),
            ("Gupshup WhatsApp",number,{"app_name":"example"},"api.gupshup.io"),
            ("Infobip WhatsApp",number,{"host":"test.api.infobip.com"},"test.api.infobip.com"),
            ("Vonage WhatsApp",number,{},"api.nexmo.com"),
            ("Sinch WhatsApp",number,{"region":"eu","project_id":"a"*8+"-aaaa-aaaa-aaaa-"+"a"*12,"app_id":"A"*26},"eu.conversation.api.sinch.com")]
        for provider,sender,settings,host in configs:
            self.assertTrue(p.build(provider,sender,to,"hello",settings)["url"].startswith("https://"+host+"/"))
        with self.assertRaises(ValueError):p.build("Infobip WhatsApp",number,to,"hello",{"host":"evil.test"})
    def test_meta_acceptance_not_delivery(self):
        def fake(req,token):return {"contacts":[{"wa_id":"923111234567"}],"messages":[{"id":"wamid.A"}]}
        self.assertEqual(meta_send.send("123456","v24.0","+923111234567","test","test",fake),"wamid.A")
        with self.assertRaises(ValueError):meta_send.send("123456","v24.0","+923000000000","test","test",fake)
