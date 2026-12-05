import unittest
from abenext_connect.intelligence.statement_rows import suggest_rows
from abenext_connect.intelligence.review import review_text


class StatementRows(unittest.TestCase):
    def test_bank(self):
        text = "Date | Description | Withdrawal | Deposit | Balance\n2026-12-01 | Rent | 250.00 | | 750.00\n2026-12-02 | Sale | | 100.00 | 850.00"
        result = suggest_rows(text, "Bank Statement")
        self.assertEqual(len(result["rows"]), 2)
        self.assertEqual(result["rows"][0]["Withdrawal"], "250.00")
        self.assertEqual(result["rows"][1]["Deposit"], "100.00")

    def test_card_reject_ambiguity(self):
        text = "Date\tDescription\tCharge\tCredit/Payment\n2026-12-01\tShop\t20.00\t\n01/02/2026\tShop\t20.00\t\n2026-12-02\tShop\t20.00\t10.00"
        result = suggest_rows(text, "Credit Card Statement")
        self.assertEqual(len(result["rows"]), 1)
        self.assertEqual(result["skipped"], 2)

    def test_no_inference(self):
        self.assertFalse(suggest_rows("2026-12-01 Shop 25.00", "Bank Statement")["header_found"])

    def test_invoice(self):
        text = "Description  Qty  Unit price  Amount\nService  2  10.00  20.00\nBad  2  10.00  50.00"
        result = suggest_rows(text, "Vendor Bill")
        self.assertEqual(len(result["rows"]), 1)
        self.assertEqual(result["skipped"], 1)

    def test_pipeline(self):
        result = review_text("Bank Statement\nOpening Balance: 100.00\nClosing Balance: 80.00\nDate | Description | Withdrawal | Deposit\n2026-12-01 | Fee | 20.00 | ")
        self.assertEqual(len(result["row_candidates"]["rows"]), 1)
        self.assertFalse(result["posting_enabled"])

    def test_invoice_variant_headers_and_partial_printed_rows(self):
        text = "Product / Service  Units  Unit cost  Line amount\nTraining  2  95  190\nTotal  190"
        result = suggest_rows(text, "Sales Invoice")
        self.assertEqual(len(result["rows"]), 1)
        self.assertEqual(result["rows"][0]["Amount"], "190.00")
        result = suggest_rows("Service  Total\nTraining  $190\nSubtotal  $190\nUnrelated  $20", "Vendor Bill")
        self.assertEqual(len(result["rows"]), 1)
        self.assertEqual(result["rows"][0]["Quantity"], "")
        self.assertEqual(result["rows"][0]["Rate"], "")
        self.assertEqual(result["rows"][0]["Amount"], "190.00")
