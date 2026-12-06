import unittest
from abenext_connect.finance import online_bank_register as r
from abenext_connect.finance.statement_reconcile import compare

class OnlineBankRegisterTests(unittest.TestCase):
    def test_scoped_debit_and_credit(self):
        row={"Id":"1","TxnDate":"2026-12-01","CurrencyRef":{"value":"USD"},"TotalAmt":10,"AccountRef":{"value":"2"},"Credit":False,"DocNumber":"A"}
        self.assertEqual(r.parse({"QueryResponse":{"Purchase":[row]}},"Purchase","2","USD","2026-12-01","2026-12-31")[0]["amount"],"-10.00")
        row["Credit"]=True
        self.assertEqual(r.parse({"QueryResponse":{"Purchase":[row]}},"Purchase","2","USD","2026-12-01","2026-12-31"),[])
        row["DepositToAccountRef"]={"value":"2"}
        self.assertEqual(r.parse({"QueryResponse":{"Deposit":[row]}},"Deposit","2","USD","2026-12-01","2026-12-31")[0]["amount"],"10.00")
        self.assertEqual(r.parse({"QueryResponse":{"Deposit":[row]}},"Deposit","3","USD","2026-12-01","2026-12-31"),[])
        self.assertEqual(r.parse({"QueryResponse":{"Deposit":[row]}},"Deposit","2","CAD","2026-12-01","2026-12-31"),[])
    def test_invalid_query_and_incomplete_result(self):
        with self.assertRaises(ValueError):r.query("Invoice","2026-12-01","2026-12-31")
        with self.assertRaises(ValueError):r.query("Deposit","2026-01-01","2026-12-31")
        with self.assertRaises(ValueError):r.parse({"QueryResponse":{"totalCount":100}},"Deposit","2","USD","2026-12-01","2026-12-31")
    def test_duplicate_competition_beyond_display_limit(self):
        rows=[{"txn_id":str(i),"date":"2026-12-01","amount":"10.00","reference":str(i)} for i in range(30)]
        summary={"period_start":"2026-12-01","period_end":"2026-12-31","movements":[{"date":"2026-12-01","amount":"10.00","reference":""},{"date":"2026-12-01","amount":"10.00","reference":"29"}]}
        result=compare(summary,rows)
        self.assertEqual(result["counts"],{"Competing candidate":2})
