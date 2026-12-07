import unittest
from abenext_connect.intelligence.document_types import catalog, review_fields, suggested_type, invoice_review_notes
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

    def test_layout_invoice_headers_and_money(self):
        text = (
            "INVOICE\n"
            "DATE                       INVOICE NO\n"
            "10/05/2026                 0032154           Example Food Safety\n"
            "Student:\n"
            "Example Restaurant\n"
            "Subtotal                  $680.00\n"
            "Sales Tax                 $0.00\n"
            "Total                     $680.00\n"
        )
        result = review_text(text)
        self.assertEqual(result["suggested_type"], "Invoice (direction unverified)")
        self.assertEqual(result["field_candidates"], {
            "Reference": "0032154", "Subtotal": "680.00", "Tax": "0.00", "Total": "680.00",
        })
        self.assertEqual(result["field_review_notes"]["Date"], ["10/05/2026"])
        self.assertEqual(result["field_review_notes"]["Printed party (verify direction and master ID)"], ["Example Restaurant"])
        self.assertFalse(result["posting_enabled"])

    def test_unambiguous_numeric_invoice_date(self):
        self.assertEqual(review_fields("Invoice date: 10/25/2026", "Vendor Bill"),
                         {"Date": "2026-10-25"})
        self.assertEqual(review_fields("Invoice date: 25/10/2026", "Vendor Bill"),
                         {"Date": "2026-10-25"})
        self.assertEqual(review_fields("Invoice date: 01/02/2026", "Vendor Bill"), {})

    def test_currency_and_party_not_guessed(self):
        text = "Bill to: Example Co\nTotal  $1,200.00"
        self.assertEqual(review_fields(text, "Vendor Bill"), {"Total": "1200.00"})
        self.assertIn("Printed party (verify direction and master ID)", invoice_review_notes(text))

    def test_blank_tax_does_not_borrow_next_total(self):
        text = ("INVOICE\nDATE                      INVOICE NO\n"
                "10/05/2026                0032154\n"
                "Student:\nExample Restaurant\n"
                "Payment terms: Due on Receipt\n"
                "       Subtotal          $680\n"
                "      Sales Tax\n"
                "          Total          $680\n")
        result = review_text(text)
        self.assertEqual(result["field_candidates"], {
            "Reference": "0032154", "Subtotal": "680.00", "Total": "680.00",
        })
        self.assertIn("Tax", result["field_review_notes"])
        self.assertEqual(result["field_review_notes"]["Payment terms"], ["Due on Receipt"])
        self.assertEqual(result["field_review_notes"]["Printed currency symbol (confirm currency)"], ["$"])

    def test_label_followed_by_label_does_not_borrow_value(self):
        text = "Sales Tax\nTotal: $680\nSubtotal: $680"
        self.assertNotIn("Tax", review_fields(text, "Vendor Bill"))

    def test_explicit_tax_remains_and_mismatch_is_flagged(self):
        text = "Subtotal: 680\nTax: 680\nTotal: 680"
        self.assertEqual(review_fields(text, "Vendor Bill")["Tax"], "680.00")
        self.assertIn("Amount check", invoice_review_notes(text))

    def test_party_roles_remain_separate(self):
        notes = invoice_review_notes("INVOICE\nStudent:\nExample Restaurant\nSupplier: Example Training\nTotal: 680")
        self.assertEqual(notes["Printed customer"], ["Example Restaurant"])
        self.assertEqual(notes["Printed vendor"], ["Example Training"])
        self.assertNotIn("Party", review_fields("Student: Example Restaurant\nTotal: 680", "Sales Invoice"))

    def test_alternate_invoice_labels_and_heading_not_party(self):
        text = ("INVOICE\nInvoice ID: INV-144153\nIssued date: December 5, 2026\n"
                "Date due: 15-Dec-2026\nCustomer name: Example LLC\nTotal: 190.00")
        values = review_fields(text, "Sales Invoice")
        self.assertEqual(values["Reference"], "INV-144153")
        self.assertEqual(values["Date"], "2026-12-05")
        self.assertEqual(values["Due Date"], "2026-12-15")
        self.assertEqual(invoice_review_notes(text)["Printed customer"], ["Example LLC"])
        self.assertNotIn("Printed party (verify direction and master ID)",
                         invoice_review_notes("Customer:\nINVOICE\nTotal: 190"))

    def test_statement_period_and_printed_balance_rows(self):
        text = ("Bank Statement\nStatement Period: 05/31/2026 to 6/30/2026\n"
                "Date | Description | Withdraws | Deposits | Balance\n"
                "5/31/2026 | Previous Balance | | | $100.00\n"
                "6/30/2026 | Ending Balance | | | $80.00")
        result = review_fields(text, "Bank Statement")
        self.assertEqual(result["Period Start"], "2026-05-31")
        self.assertEqual(result["Period End"], "2026-06-30")
        self.assertEqual(result["Opening Balance"], "100.00")
        self.assertEqual(result["Closing Balance"], "80.00")

    def test_simple_invoice_label_and_payment_metadata(self):
        result = review_fields("INVOICE\nInvoice: 00042\nInvoice date: 14.07.2026\nTotal: $48.50", "Sales Invoice")
        self.assertEqual(result["Reference"], "00042")
        self.assertEqual(result["Date"], "2026-07-14")
        result = review_fields("Payment Voucher\nVoucher no: PV-10\nPaid to: Sample Vendor\nAmount paid: $48.50\nPayment method: Bank transfer", "Payment Voucher")
        self.assertEqual(result["Reference"], "PV-10")
        self.assertEqual(result["Party"], "Sample Vendor")
        self.assertEqual(result["Total"], "48.50")

    def test_explicit_seller_and_buyer_ocr_evidence(self):
        notes = invoice_review_notes("INVOICE\nSeller: Example Supply LLC\nBill to: Example Buyer Inc\nTotal: 680")
        self.assertEqual(notes["Printed vendor"], ["Example Supply LLC"])
        self.assertEqual(notes["Printed customer"], ["Example Buyer Inc"])
        notes = invoice_review_notes("INVOICE\nInvoice from: Example Supply LLC\nCustomer: Example Buyer Inc\nTotal: 680")
        self.assertEqual(notes["Printed vendor"], ["Example Supply LLC"])
        self.assertNotIn("Party", review_fields("Seller: Example Supply LLC\nTotal: 680", "Vendor Bill"))

    def test_boa_dated_summary_fields(self):
        text = ("Bank of America, N.A.\n"
                "for March 1, 2026 to March 31, 2026        Account number: 1234 5678 1859\n"
                "Beginning balance on March 1, 2026    $4,000.00    # of deposits/credits: 2\n"
                "Ending balance on March 31, 2026      $25.00       # of items: 8\n")
        self.assertEqual(review_fields(text, "Bank Statement"), {
            "Institution": "Bank of America, N.A.", "Account Last Four": "1859",
            "Period Start": "2026-03-01", "Period End": "2026-03-31",
            "Opening Balance": "4000.00", "Closing Balance": "25.00",
        })

    def test_boa_summary_conflict_and_no_currency_guess(self):
        text = ("Bank of America, N.A.\n"
                "for March 1, 2026 to March 31, 2026\n"
                "Beginning balance on March 1, 2026    $100.00    # of deposits: 1\n"
                "Opening Balance: 200.00\n"
                "Ending balance on March 30, 2026     $25.00\n"
                "Account number: XXXX 1234\nAccount number: XXXX 5678\n")
        result = review_fields(text, "Bank Statement")
        for field in ("Opening Balance", "Closing Balance", "Account Last Four", "Currency"):
            self.assertNotIn(field, result)


    def test_supplemental_printed_statement_fields(self):
        from abenext_connect.intelligence.document_types import printed_review_fields
        text="Bank Statement\nAccount holder: Example Company\nDeposits and other additions  $6,215.00\nService fees  -$45.00\fService fees: 999.00"
        fields=printed_review_fields(text,"Bank Statement")
        self.assertEqual(fields["Account holder"],["Example Company"])
        self.assertEqual(fields["Total deposits"],["$6,215.00"])
        self.assertEqual(fields["Service charges"],["-$45.00"])
        self.assertNotIn("Currency",fields)

    def test_card_and_invoice_printed_evidence(self):
        from abenext_connect.intelligence.document_types import printed_review_fields
        fields=printed_review_fields("Credit Card Statement\nMinimum payment due: $25.00\nPayment due date: 10/05/2026\nInterest charged: $4.00","Credit Card Statement")
        self.assertEqual(fields["Payment due date"],["10/05/2026"])
        self.assertEqual(fields["Minimum payment"],["$25.00"])
        self.assertEqual(fields["Interest"],["$4.00"])
        fields=printed_review_fields("Invoice\nTerms: Net 30\nPO Number: PO-14\nDiscount: 10.00\nDiscount: 20.00\nAmount paid: 0.00","Vendor Bill")
        self.assertEqual(fields["Payment terms"],["Net 30"])
        self.assertEqual(fields["Purchase order"],["PO-14"])
        self.assertEqual(fields["Discount"],["10.00","20.00"])
        self.assertEqual(fields["Amount paid"],["0.00"])

    def test_deposit_breakdown_is_evidence_not_posting(self):
        from abenext_connect.intelligence.review import review_text
        result=review_text("Deposit Slip\nDeposit total: 100.00\nBank name: Example Bank\nCash: 20.00\nTotal checks: 80.00",selected_kind="Deposit Slip")
        self.assertEqual(result["printed_fields"]["Cash"],["20.00"])
        self.assertEqual(result["printed_fields"]["Cheques"],["80.00"])
        self.assertEqual(result["field_candidates"]["Total"],"100.00")
        self.assertNotIn("Cash",result["field_candidates"])
        self.assertFalse(result["posting_enabled"])
