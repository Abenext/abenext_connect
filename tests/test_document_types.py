import unittest
from abenext_connect.intelligence.document_types import catalog, review_fields, suggested_type
from abenext_connect.intelligence.review import review_text


class DocumentTypesTests(unittest.TestCase):
    def test_catalog(self):
        types = catalog()
        self.assertIn("Withdrawal", types["Bank Statement"]["columns"])
        self.assertIn("Charge", types["Credit Card Statement"]["columns"])
        self.assertIn("QuickBooks Item/Account", types["Sales Invoice"]["columns"])
        self.assertEqual(len(types), 24)

    def test_explicit_candidates(self):
        self.assertEqual(review_fields("Invoice number: INV-1\nTotal: 125.50\nCurrency: USD\nDate: 2026-12-01", "Sales Invoice"),
                         {"Reference": "INV-1", "Total": "125.50", "Currency": "USD", "Date": "2026-12-01"})

    def test_ambiguity_blank(self):
        self.assertEqual(review_fields("Total: 1,200.00\nGrand total: 1300.00\nDate: 01/02/2026", "Vendor Bill"), {})
        self.assertEqual(review_fields("Opening Balance: 20.00\nOpening Balance: 30.00", "Bank Statement"), {})

    def test_invoice_direction(self):
        result = review_text("Commercial invoice\nBill to: Example customer\nInvoice number: INV-1\nTotal amount: 40.00\nCurrency: USD")
        self.assertEqual(result["suggested_type"], "Invoice (direction unverified)")
        self.assertFalse(result["posting_enabled"])
        self.assertEqual(result["field_candidates"]["Total"], "40.00")
