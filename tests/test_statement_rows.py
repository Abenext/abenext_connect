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

    def test_sparse_bank_rows_require_balance_and_column_evidence(self):
        header = f"{'Date':<14}{'Description':<28}{'Withdraws':>14}{'Deposits':>14}{'Balance':>14}"
        def line(d, desc, withdrawal, deposit, balance):
            return f"{d:<14}{desc:<28}{withdrawal:>14}{deposit:>14}{balance:>14}"
        text = "\n".join(["Bank Statement", "Statement Period: 05/31/2026 to 6/30/2026",
                          "Opening Balance: $100.00", header,
                          line("6/1/2026","Office rent","$20.00","","$80.00"),
                          line("6/2/2026","Customer receipt","","$10.00","$90.00"),
                          line("6/3/2026","Unclear debit","$15.00","","$80.00")])
        result = suggest_rows(text, "Bank Statement")
        self.assertEqual(len(result["rows"]), 2)
        self.assertEqual(result["rows"][0]["Date"], "2026-06-01")
        self.assertEqual(result["rows"][0]["Withdrawal"], "20.00")
        self.assertEqual(result["rows"][1]["Deposit"], "10.00")
        self.assertEqual(result["skipped"], 1)

    def test_invoice_rate_precision_and_payment_rows(self):
        result = suggest_rows("Description  Hours  Rate  Amount\nConsulting  4  12.125  $48.50", "Sales Invoice")
        self.assertEqual(result["rows"][0]["Rate"], "12.125")
        result = suggest_rows("Description  Amount\nConsulting  $48.50", "Payment Voucher")
        self.assertEqual(result["rows"][0]["Amount"], "48.50")
        self.assertEqual(result["rows"][0]["QuickBooks Account"], "")

    def test_explicit_bank_rows_require_consistent_running_balance(self):
        text = ("Bank Statement\nOpening Balance: 100.00\n"
                "Date | Description | Withdrawal | Deposit | Balance\n"
                "2026-12-01 | Rent | 20.00 | | 80.00\n"
                "2026-12-02 | Receipt | | 10.00 | 90.00\n"
                "2026-12-03 | Incorrect fee | 15.00 | | 80.00")
        result = suggest_rows(text, "Bank Statement")
        self.assertEqual(len(result["rows"]), 2)
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(result["rows"][-1]["Balance"], "90.00")

    def test_explicit_bank_rows_without_balance_remain_reviewable(self):
        text = ("Bank Statement\nOpening Balance: 100.00\n"
                "Date | Description | Withdrawal | Deposit\n"
                "2026-12-01 | Rent | 20.00 | ")
        result = suggest_rows(text, "Bank Statement")
        self.assertEqual(len(result["rows"]), 1)
        self.assertEqual(result["rows"][0]["Withdrawal"], "20.00")
        self.assertEqual(result["skipped"], 0)
