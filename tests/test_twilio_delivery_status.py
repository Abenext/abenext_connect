import json
import unittest
from abenext_connect.communications import twilio_transport as twilio

class TwilioDeliveryTests(unittest.TestCase):
    def test_exact_readback(self):
        account="AC"+"a"*32
        identity="SM"+"b"*32
        fields={"From":"whatsapp:+923001234567","To":"whatsapp:+923111234567","Body":"Example"}
        row={"account_sid":account,"sid":identity,"direction":"outbound-api",
             "from":fields["From"],"to":fields["To"],"body":fields["Body"],"status":"delivered"}
        def requester(method,url,key,secret,limit):
            self.assertEqual(method,"GET")
            self.assertEqual(url,twilio.message_path(account,identity)+".json")
            return json.dumps(row).encode(),"application/json"
        proof=twilio.delivery_status(account,identity,fields,"key","secret",requester)
        self.assertTrue(proof["delivered"])
        row["status"]="undelivered"
        self.assertFalse(twilio.delivery_status(account,identity,fields,"key","secret",requester)["accepted"])
        with self.assertRaises(ValueError):
            twilio.verify_send(account,identity,fields,"key","secret",requester)
        row["to"]="whatsapp:+923221234567"
        with self.assertRaises(ValueError):
            twilio.delivery_status(account,identity,fields,"key","secret",requester)

    def test_delivery_does_not_regress(self):
        self.assertEqual(twilio.next_delivery_status("queued","sent"),"sent")
        self.assertEqual(twilio.next_delivery_status("read","sent"),"read")
        self.assertEqual(twilio.next_delivery_status("delivered","failed"),"delivered")
        self.assertEqual(twilio.next_delivery_status("sent","undelivered"),"undelivered")
        self.assertEqual(twilio.next_delivery_status("failed","queued"),"failed")
        with self.assertRaises(ValueError):
            twilio.next_delivery_status("queued","unexpected")
