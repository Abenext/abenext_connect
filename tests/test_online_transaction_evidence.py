import unittest
from abenext_connect.finance.online_review import transaction_evidence

class OnlineTransactionEvidenceTests(unittest.TestCase):
    def test_invoice_and_linked_payment(self):
        candidate={"entity":"Invoice","reference":"INV-1","party":"1","total":"10.00","currency":"USD","body":{"TxnDate":"2026-12-01"}}
        row={"Id":"42","DocNumber":"INV-1","CustomerRef":{"value":"1"},"TxnDate":"2026-12-01","TotalAmt":10,"CurrencyRef":{"value":"USD"},"LinkedTxn":[{"TxnType":"Payment","TxnId":"56"}]}
        result=transaction_evidence({"QueryResponse":{"Invoice":[row]}},candidate)
        self.assertEqual(result["matches"],["42"])
        self.assertTrue(result["details"][0]["exact_candidate"])
        self.assertEqual(result["details"][0]["linked_payments"],[{"type":"Payment","id":"56"}])
        self.assertFalse(result["posting_enabled"])
        row["CustomerRef"]["value"]="2"
        result=transaction_evidence({"QueryResponse":{"Invoice":[row]}},candidate)
        self.assertFalse(result["details"][0]["exact_candidate"])
        self.assertEqual(result["outcome"],"Possible duplicate")
    def test_bill_payment_and_empty(self):
        candidate={"entity":"Bill","reference":"B-1","party":"1","total":"10.00","currency":"USD","body":{"TxnDate":"2026-12-01"}}
        row={"Id":"42","DocNumber":"B-1","VendorRef":{"value":"1"},"LinkedTxn":[{"TxnType":"BillPaymentCheck","TxnId":"55"}]}
        self.assertEqual(transaction_evidence({"QueryResponse":{"Bill":[row]}},candidate)["details"][0]["linked_payments"][0]["id"],"55")
        self.assertEqual(transaction_evidence({"QueryResponse":{}},candidate)["matches"],[])
        self.assertFalse(transaction_evidence({"QueryResponse":{}},candidate)["complete_uniqueness_proof"])
