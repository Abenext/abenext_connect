import unittest
from abenext_connect.intelligence import approval_policy as a
from abenext_connect.intelligence.draft_policy import empty_review


class ApprovalPolicyTests(unittest.TestCase):
    def test_independence(self):
        self.assertTrue(a.independent("reviewer","Administrator","reviewer"))
        self.assertFalse(a.independent("Administrator","Administrator","Administrator"))
        self.assertFalse(a.independent("other","Administrator","reviewer"))

    def test_freeze(self):
        p=empty_review("Bank Statement")
        h=a.freeze(p,"cfg",1,"a"*64)
        p["fields"]["Opening Balance"]="12"
        self.assertNotEqual(h,a.freeze(p,"cfg",1,"a"*64))

    def test_invoice_validation(self):
        p=empty_review("Sales Invoice")
        p["fields"].update({"Party":"C123","Reference":"INV1","Date":"2026-12-01","Currency":"USD","Total":"10.00","Tax":"0.00"})
        p["rows"]=[{"Description":"Service","Quantity":"1","Rate":"10","Amount":"10","QuickBooks Item/Account":"I123"}]
        records=[{"kind":"Customer","active":True,"list_id":"C123"},
                 {"kind":"Item","active":True,"list_id":"I123","subtype":"ItemService"}]
        result=a.validate(p,"cfg","a"*64,"Administrator",records)
        self.assertFalse(result["posting_enabled"])
        self.assertEqual(len(result["duplicate_key"]),64)
        p["fields"]["Total"]="11"
        with self.assertRaises(ValueError):
            a.validate(p,"cfg","a"*64,"Administrator",records)
        p["fields"]["Total"]="10"
        records[1]["active"]=False
        with self.assertRaises(ValueError):
            a.validate(p,"cfg","a"*64,"Administrator",records)

    def test_review_only(self):
        p=empty_review("Other Documents")
        p["fields"]["Description"]="Test"
        self.assertEqual(a.validate(p,"cfg","a"*64,"Administrator")["mode"],"Document review only")
