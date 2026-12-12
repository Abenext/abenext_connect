import unittest
from abenext_connect.licensing_v2 import operation_policy as p

class UsagePolicyTests(unittest.TestCase):
    def test_stable_digest_and_exact_meter(self):
        def make(payload):return p.operation("connect.whatsapp.send","send","op-123456","a"*64,payload,1)
        self.assertEqual(make({"a":1,"b":2}),make({"b":2,"a":1}))
        self.assertNotEqual(make({"a":1})["payload_digest"],make({"a":2})["payload_digest"])
        self.assertEqual(make({})["meter"],"messages.count")
        with self.assertRaises(ValueError):p.operation("connect.whatsapp.send","send","op-123456","a"*64,{},0)
    def test_no_blind_retry_and_reconciliation(self):
        for state in ("Requested","Reserved"):self.assertTrue(p.can_reserve(state))
        for state in ("Started","Settlement pending","Held","Settled","Released"):self.assertFalse(p.can_reserve(state))
        self.assertTrue(p.outcome_allowed("Reserved",None,"unused"))
        self.assertFalse(p.outcome_allowed("Reserved",None,"used"))
        self.assertTrue(p.outcome_allowed("Started",None,"unknown"))
        self.assertTrue(p.outcome_allowed("Held","unknown","used"))
        self.assertTrue(p.outcome_allowed("Held","unknown","unused"))
        self.assertFalse(p.outcome_allowed("Settled","used","unused"))
        self.assertFalse(p.outcome_allowed("Settlement pending","used","unused"))
