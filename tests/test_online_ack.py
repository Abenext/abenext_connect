import unittest
from abenext_connect.finance.online_ack import verify

class OnlineAckTests(unittest.TestCase):
    def test_readback(self):
        detail="SalesItemLineDetail"
        line={"DetailType":detail,"Amount":"10.00",detail:{"ItemRef":{"value":"3"},"Qty":"2","UnitPrice":"5.00"}}
        body={"DocNumber":"INV1","TxnDate":"2026-12-01","CustomerRef":{"value":"2"},"Line":[line]}
        candidate={"entity":"Invoice","body":body,"currency":"USD","total":"10.00"}
        row={**body,"Id":"4","SyncToken":"0","TotalAmt":10,"CurrencyRef":{"value":"USD"}}
        self.assertTrue(verify(candidate,{"Invoice":{"Id":"4"}},{"Invoice":row})["verified"])
        row["TotalAmt"]=11
        with self.assertRaises(ValueError):verify(candidate,{"Invoice":{"Id":"4"}},{"Invoice":row})
