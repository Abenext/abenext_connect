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

    def test_duplicate_candidate_scope_and_case(self):
        fields = {"Party":"C123","Reference":" INV-1 "}
        self.assertEqual(a.invoice_identity("Sales Invoice",fields),("Sales Invoice","C123","inv-1"))
        self.assertNotEqual(a.invoice_identity("Sales Invoice",fields),a.invoice_identity("Vendor Bill",fields))
        self.assertNotEqual(a.invoice_identity("Sales Invoice",fields),a.invoice_identity("Sales Invoice",{"Party":"C124","Reference":"INV-1"}))
        self.assertIsNone(a.invoice_identity("Sales Invoice",{"Party":"","Reference":"INV-1"}))
        self.assertIsNone(a.invoice_identity("Bank Statement",fields))

    def test_approval_freeze_includes_validation_and_revision(self):
        p = empty_review("Bank Statement")
        original = a.freeze(p,"cfg",1,"a"*64,"snapshot",{"mode":"Balance validation"})
        self.assertNotEqual(original,a.freeze(p,"cfg",2,"a"*64,"snapshot",{"mode":"Balance validation"}))
        self.assertNotEqual(original,a.freeze(p,"cfg",1,"a"*64,"snapshot",{"mode":"Changed"}))
        self.assertFalse(a.independent("requester","requester","reviewer"))


    def test_reference_only_is_not_confirmed_duplicate(self):
        fields = {"Party":"", "Reference":" 0032154 "}
        self.assertEqual(a.invoice_reference("Invoice (direction unverified)", fields), "0032154")
        self.assertEqual(a.invoice_reference("Sales Invoice", fields), "0032154")
        self.assertIsNone(a.invoice_identity("Invoice (direction unverified)", fields))
        self.assertIsNone(a.invoice_reference("Bank Statement", fields))
        self.assertIsNone(a.invoice_reference("Vendor Bill", {"Reference":" "}))
        self.assertNotEqual(a.invoice_reference("Sales Invoice", fields), a.invoice_reference("Sales Invoice", {"Reference":"32154"}))


    def test_explicit_invoice_adjustment_arithmetic_is_review_only(self):
        payload=empty_review("Vendor Bill")
        payload["fields"].update({"Subtotal":"100.00","Tax":"9.00","Total":"102.00"})
        payload["rows"]=[{"Description":"Service","Quantity":"1","Rate":"100","Amount":"100","QuickBooks Item/Account":"","QuickBooks Account":""}]
        result=a.invoice_arithmetic(payload,"10.00","3.00")
        self.assertTrue(result["balanced"])
        self.assertTrue(result["review_only"])
        self.assertFalse(result["posting_enabled"])
        self.assertFalse(a.invoice_arithmetic(payload,"0","0")["balanced"])
        with self.assertRaises(ValueError):
            a.invoice_arithmetic(payload,"","0")

    def test_qc_attestation_requires_explicit_boolean_checks(self):
        checks=dict.fromkeys(a.QC_KEYS,True)
        self.assertEqual(a.qc_attestation(checks),checks)
        checks["source_header"]="true"
        with self.assertRaises(ValueError):
            a.qc_attestation(checks)
