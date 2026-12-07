import unittest
from copy import deepcopy
from abenext_connect.intelligence.statement_mapping import suggest_accounts, restore_row_positions

class StatementMappingTests(unittest.TestCase):
    def test_approved_examples_and_conflicts(self):
        p={"kind":"Bank Statement","fields":{"Institution":"Example Bank","Account Last Four":"1234","Currency":"USD"},"rows":[{"Description":"Office rent","Withdrawal":"10","Deposit":"","QuickBooks Account":""}]}
        prior=deepcopy(p);prior["rows"][0]["QuickBooks Account"]="10"
        records=[{"kind":"Account","id":"10","active":True,"name":"Rent"},{"kind":"Account","id":"20","active":True,"name":"Other"}]
        self.assertEqual(suggest_accounts(p,[("a",prior)],records,"Online"),[])
        self.assertEqual(suggest_accounts(p,[("a",prior),("a",prior)],records,"Online"),[])
        self.assertEqual(suggest_accounts(p,[("a",prior),("b",prior)],records,"Online")[0]["list_id"],"10")
        conflicting=deepcopy(prior);conflicting["rows"][0]["QuickBooks Account"]="20"
        self.assertEqual(suggest_accounts(p,[("a",prior),("b",prior),("c",conflicting)],records,"Online"),[])
        conflicting["fields"]["Account Last Four"]="9999"
        self.assertEqual(suggest_accounts(p,[("a",prior),("b",conflicting)],records,"Online"),[])
        records[0]["active"]=False
        self.assertEqual(suggest_accounts(p,[("a",prior),("b",prior)],records,"Online"),[])

    def test_blank_rows_do_not_shift_mapping(self):
        original = [{"Description": "  "}, {"Description": "Rent"}, {"Description": ""}, {"Description": "Fee"}]
        normalized = [{"Description": "Rent"}, {"Description": "Fee"}]
        matches = [{"row": 0, "list_id": "10"}, {"row": 1, "list_id": "20"}]
        self.assertEqual([row["row"] for row in restore_row_positions(matches, original, normalized)], [1, 3])
        with self.assertRaises(ValueError):
            restore_row_positions(matches, original, normalized[:1])
        with self.assertRaises(ValueError):
            restore_row_positions([{"row": 2}], original, normalized)


    def test_explicit_bank_fee_unique_expense_suggestion(self):
        from abenext_connect.intelligence.statement_mapping import explicit_bank_fee
        row={"Description":"Monthly Maintenance Fee","Withdrawal":"45.00","Deposit":"","QuickBooks Account":""}
        masters=[{"kind":"Account","active":True,"list_id":"F1","name":"Bank Service Charges","account_type":"Expense"}]
        self.assertEqual(explicit_bank_fee("Bank Statement",row,masters,"Desktop")["list_id"],"F1")
        p={"kind":"Bank Statement","fields":{},"rows":[row]}
        self.assertEqual(suggest_accounts(p,[],masters,"Desktop")[0]["basis"],"Explicit bank fee label")
        for change in ({"Description":"Wire transfer to vendor"},{"Description":"Fee refund"},{"Withdrawal":"","Deposit":"45.00"},{"Description":"Bank Service Charges refund"}):
            self.assertIsNone(explicit_bank_fee("Bank Statement",dict(row,**change),masters,"Desktop"))
        self.assertIsNone(explicit_bank_fee("Credit Card Statement",row,masters,"Desktop"))
        self.assertIsNone(explicit_bank_fee("Bank Statement",row,masters+[dict(masters[0],list_id="F2")],"Desktop"))
        self.assertIsNone(explicit_bank_fee("Bank Statement",row,[dict(masters[0],active=False)],"Desktop"))


    def test_transaction_candidates_are_not_account_assignments(self):
        from abenext_connect.intelligence.statement_mapping import transaction_candidates
        p={"kind":"Bank Statement","fields":{},"rows":[
            {"Description":"EXAMPLE SUPPLIER ACH PAYMENT","Withdrawal":"100","Deposit":""},
            {"Description":"Online Banking transfer from Checking","Withdrawal":"","Deposit":"20"},
            {"Description":"NOTEXAMPLE SUPPLIERX","Withdrawal":"15","Deposit":""},
            {"Description":"Example Customer refund","Withdrawal":"5","Deposit":""}]}
        records=[{"kind":"Vendor","active":True,"list_id":"V1","name":"Example Supplier"},
                 {"kind":"Customer","active":True,"list_id":"C1","name":"Example Customer"}]
        result=transaction_candidates(p,records,"Desktop")
        self.assertEqual(result[0]["party_candidates"][0]["list_id"],"V1")
        self.assertEqual(result[1]["transaction_type"],"Transfer candidate")
        self.assertEqual(result[2]["party_count"],0)
        self.assertEqual(result[3]["transaction_type"],"Refund / reversal candidate")
        self.assertTrue(all("account" not in row and row["review_required"] for row in result))
        self.assertEqual(suggest_accounts(p,[],records,"Desktop"),[])
