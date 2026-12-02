import unittest
from abenext_connect.communications import provider_connection as p

class ProviderConnectionTests(unittest.TestCase):
    def test_all_provider_checks(self):
        uid="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        app="0"+"A"*25
        checks=[
            ("360dialog WhatsApp",{"phone_id":"123456"},{"health_status":{"can_send_message":"AVAILABLE","entities":[{"entity_type":"PHONE_NUMBER","id":"123456"}]}},"waba-v2.360dialog.io"),
            ("Gupshup WhatsApp",{"app_id":uid,"app_name":"testapp"},{"business":{"contactName":"not returned"}},"api.gupshup.io"),
            ("Infobip WhatsApp",{"host":"test.api.infobip.com"},{"templates":[]},"test.api.infobip.com"),
            ("Vonage WhatsApp",{"app_id":uid,"api_key":"testkey"},{"id":uid,"capabilities":{"messages":{}}},"api.nexmo.com"),
            ("Sinch WhatsApp",{"project_id":uid,"app_id":app,"region":"eu","access_key":"testkey"},{"id":app,"channel_credentials":[{"channel":"WHATSAPP","token":"not returned"}]},"eu.conversation.api.sinch.com")]
        for provider,settings,payload,host in checks:
            def fake(url,headers,auth):
                self.assertTrue(url.startswith("https://"+host+"/"))
                self.assertNotIn("secret-test",url)
                return payload
            result=p.check(provider,"+923001234567",settings,"secret-test",fake)
            self.assertNotIn("not returned",result)
        with self.assertRaises(ValueError):p.request("Infobip WhatsApp","+923001234567",{"host":"evil.test"},"secret-test")
        with self.assertRaises(ValueError):p.result("360dialog WhatsApp",{"phone_id":"123456"},{"health_status":{"can_send_message":"AVAILABLE","entities":[]}})
    def test_unknown_schema_denied(self):
        with self.assertRaises(ValueError):p.normalize("Gupshup WhatsApp",{"app_id":"test"})
