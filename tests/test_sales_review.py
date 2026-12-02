import unittest
from abenext_connect.intelligence.review import review_text
from abenext_connect.intelligence.statement_rows import suggest_rows
from abenext_connect.intelligence.approval_policy import validate
from abenext_connect.intelligence.draft_policy import empty_review


class SalesReviewTests(unittest.TestCase):
    def test_pos_and_rows(self):
        text="POS sales summary\nCash and card sales\nReport date: 2026-12-01\nCurrency: USD\nDate | Payment Method | Gross Amount | Tax | Refund | Net Amount\n2026-12-01 | Cash | 100.00 | 5.00 | 0.00 | 100.00\n2026-12-01 | Card | 50.00 | 2.50 | 0.00 | 50.00"
        result=review_text(text)
        self.assertEqual(result["suggested_type"],"POS Sales Summary")
        self.assertEqual(len(result["row_candidates"]["rows"]),2)
        self.assertEqual(result["field_candidates"]["Date"],"2026-12-01")

    def test_explicit_type_and_account_suffix(self):
        result=review_text("Institution: Example Bank\nAccount last four: 1234\nOpening Balance: 100.00", "Bank Statement")
        self.assertEqual(result["field_candidates"]["Account Last Four"],"1234")
        self.assertTrue(result["type_selected_by_operator"])
        self.assertFalse(result["posting_enabled"])

    def test_totals_and_mismatch(self):
        payload=empty_review("Daily Sales Report")
        payload["fields"].update({"Date":"2026-12-01","Currency":"USD","Gross Sales":"100","Discounts":"0","Tax":"5","Refunds":"0","Net Sales":"100"})
        payload["rows"]=suggest_rows("Date | Payment Method | Gross Amount | Tax | Refund | Net Amount\n2026-12-01 | Cash | 100 | 5 | 0 | 100","Daily Sales Report")["rows"]
        result=validate(payload,"cfg","a"*64,"Administrator")
        self.assertTrue(result["sales_summary"]["all_compared_totals_match"])
        self.assertFalse(result["posting_enabled"])
        payload["fields"]["Net Sales"]="99"
        with self.assertRaises(ValueError):validate(payload,"cfg","a"*64,"Administrator")

    def test_no_assumed_zeros(self):
        result=suggest_rows("Date | Payment Method | Gross Amount | Tax | Refund | Net Amount\n2026-12-01 | Cash | 100 | | 0 | 100","POS Sales Summary")
        self.assertEqual(result["rows"],[])
        self.assertEqual(result["skipped"],1)
