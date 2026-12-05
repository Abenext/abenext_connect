import base64
import unittest
from abenext_connect.intelligence.draft_policy import (
    validate_original, empty_review, normalize_review, draft_key, require_revision,
)
from abenext_connect.intelligence.document_types import CATALOG


class DraftTests(unittest.TestCase):
    def test_original(self):
        data = b"%PDF-1.7\nsample"
        name, media, raw, digest = validate_original("Bank.pdf", base64.b64encode(data).decode())
        self.assertEqual(raw, data)
        self.assertEqual(media, "application/pdf")
        self.assertEqual(len(digest), 64)
        for name in ("../Bank.pdf", "Bank.png", "Bank.exe"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_original(name, base64.b64encode(data).decode())
        with self.assertRaises(ValueError):
            validate_original("Bank.pdf", "!!!")

    def test_scope_and_revision(self):
        self.assertNotEqual(draft_key("a","1","x"), draft_key("b","1","x"))
        self.assertNotEqual(draft_key("a","1","x"), draft_key("a","2","x"))
        require_revision(1, 1)
        for bad in (0, True, "1"):
            with self.assertRaises(ValueError):
                require_revision(1, bad)

    def test_review_schema(self):
        payload = empty_review("Bank Statement")
        fields, columns, _ = CATALOG["Bank Statement"]
        row = {key:"" for key in columns}
        row["Description"] = "Office rent"
        row["Withdrawal"] = "250.00"
        result = normalize_review("Bank Statement", payload["fields"], [row])
        self.assertEqual(result["rows"][0]["Withdrawal"], "250.00")
        with self.assertRaises(ValueError):
            normalize_review("Bank Statement", {"Untrusted":"x"}, [])
        with self.assertRaises(ValueError):
            normalize_review("Bank Statement", payload["fields"], [{"Bad":"x"}])
        with self.assertRaises(ValueError):
            normalize_review("Bank Statement", payload["fields"], [row]*201)

    def test_invoice_separate_account_and_legacy_shape(self):
        kind = "Vendor Bill"
        fields = empty_review(kind)["fields"]
        old = {"Description": "Training", "Quantity": "4", "Rate": "170",
               "Amount": "680", "QuickBooks Item/Account": "ITEM-1"}
        # Historical approvals must retain the original serialized row shape.
        self.assertEqual(normalize_review(kind, fields, [old])["rows"], [old])
        new = dict(old, **{"QuickBooks Account": "ACCOUNT-1"})
        self.assertEqual(normalize_review(kind, fields, [new])["rows"], [new])
        with self.assertRaises(ValueError):
            normalize_review(kind, fields, [dict(new, Unknown="bad")])
