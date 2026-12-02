import unittest
from abenext_connect.communications import extra_inbound as p
from abenext_connect.communications.reply_policy import service_window

class DialogDispatchTests(unittest.TestCase):
    def test_status_and_inbound_binding(self):
        settings={"phone_id":"123456"}
        v={"messaging_product":"whatsapp","metadata":{"phone_number_id":"123456","display_phone_number":"923001234567"},
           "statuses":[{"id":"wamid.A","recipient_id":"923111234567","status":"delivered"}],
           "messages":[{"type":"text","id":"wamid.B","from":"923111234567","text":{"body":"hi"},"timestamp":"1800000000"}]}
        obj={"object":"whatsapp_business_account","entry":[{"changes":[{"field":"messages","value":v}]}]}
        events=p.normalize("360dialog WhatsApp",obj,"+923001234567",settings)
        self.assertEqual(events[0]["recipient"],"+923111234567")
        self.assertEqual(events[0]["status_event"],"delivered")
        self.assertTrue(service_window(int(events[1]["provider_epoch"]),1800000010))
        with self.assertRaises(ValueError):p.normalize("360dialog WhatsApp",obj,"+923222222222",settings)
    def test_old_message_block(self):
        self.assertFalse(service_window(1800000000,1800086400))
