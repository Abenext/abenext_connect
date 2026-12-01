import unittest

from abenext_connect.intelligence.classifier import classify_text


class ClassificationTests(unittest.TestCase):
    def test_short_content(self):
        self.assertEqual(classify_text("invoice").confidence, "Needs Review")

    def test_bank_statement(self):
        result = classify_text("Bank account statement for July. Opening balance, closing balance, deposits and withdrawals.")
        self.assertEqual(result.document_type, "Bank Statement")

    def test_credit_card_statement(self):
        result = classify_text("Credit card statement. Minimum payment due and credit limit are shown on this statement.")
        self.assertEqual(result.document_type, "Credit Card Statement")

    def test_invoice_direction_not_assumed(self):
        result = classify_text("Sales invoice number 234. Bill to customer. Invoice total is shown at the bottom of the document.")
        self.assertIsNone(result.document_type)
        self.assertEqual(result.confidence, "Needs Review")

    def test_vendor_bill(self):
        result = classify_text("Vendor Bill, Bill # 123, Supplier Example, Bill to Customer, Total amount due 100.")
        self.assertEqual(result.document_type, "Vendor Bill")

    def test_payroll(self):
        self.assertEqual(classify_text("Payroll register for employees with salary, gross pay and net pay figures.").category, "Payroll")

    def test_conflicting_categories(self):
        result = classify_text("Form 1040 individual income tax return. Credit card statement with minimum payment due.")
        self.assertEqual(result.confidence, "Needs Review")
        self.assertEqual(result.category, "Other")

    def test_unknown(self):
        self.assertEqual(classify_text("A long general purpose document without relevant financial evidence of any type.").category, "Other")

    def test_non_string(self):
        with self.assertRaises(TypeError):
            classify_text(None)
