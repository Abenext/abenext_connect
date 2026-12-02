import unittest
from abenext_connect.communications import policy

class CommunicationPolicyTests(unittest.TestCase):
    def test_provider_identity(self):
        self.assertEqual(policy.channel("Twilio WhatsApp","+923001234567")["identity"],"+923001234567")
        self.assertEqual(policy.channel("Meta WhatsApp","123456789")["identity"],"123456789")
        self.assertEqual(policy.channel("Frappe Email","Example@example.com","Mailbox")["identity"],"example@example.com")
        for provider,identity in [("Meta WhatsApp","https://example.com"),("Twilio WhatsApp","3001234567"),("Frappe Email","not-mail")]:
            with self.assertRaises(ValueError):policy.channel(provider,identity)
    def test_sample(self):
        self.assertEqual(policy.sample("TEST-1","Fictional","Sample")["message_text"],"Sample")
        with self.assertRaises(ValueError):policy.sample("TEST-1","Fictional","x"*2001)
        with self.assertRaises(ValueError):policy.sample("bad ref","Fictional","Sample")
