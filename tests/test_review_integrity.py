import unittest
from dataclasses import replace
from abenext_connect.finance import transaction_review as tr
from abenext_connect.intelligence.review import review_text
from abenext_connect.files.integrity import manifest, safe_name, verify


class ReviewTests(unittest.TestCase):
    def draft(self, **kw):
        args = dict(mapping="company1", source_digest="a"*64, kind="Vendor Bill",
                    party_id="vendor1", reference="B-1", posting_date="2026-01-01",
                    currency="USD", lines=[dict(item_id="item1", quantity="2",
                                               rate="10.00", amount="20.00")],
                    total="20.00", requested_by="requester")
        args.update(kw)
        return tr.prepare(**args)

    def test_approval(self):
        doc = tr.submit(self.draft(), "requester")
        with self.assertRaises(ValueError):
            tr.approve(doc, "requester", mapping="company1")
        approved = tr.approve(doc, "reviewer", mapping="company1")
        self.assertTrue(tr.is_approved(approved))
        self.assertFalse(tr.is_approved(replace(approved, total="30.00")))

    def test_mismatch(self):
        with self.assertRaises(ValueError):
            self.draft(total="20.01")
        with self.assertRaises(ValueError):
            self.draft(total=20.0)

    def test_classification_review_only(self):
        result = review_text("Vendor Bill\nBill Number: B-001\nDate: 2026-01-01\nVendor supplier\nBill to company\nTotal amount 20.00")
        self.assertTrue(result["review_required"])
        self.assertFalse(result["posting_enabled"])
        self.assertEqual(result["reference_candidates"], ["B-001"])

    def test_file_integrity(self):
        expected = manifest("Report.pdf", b"sample")
        self.assertTrue(verify(expected, b"sample"))
        self.assertFalse(verify(expected, b"changed"))
        for bad in ("../report.pdf", "CON.pdf", "folder\\report.pdf", "a\0.pdf"):
            with self.subTest(name=bad), self.assertRaises(ValueError):
                safe_name(bad)
