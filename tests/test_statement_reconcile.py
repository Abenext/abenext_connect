import unittest
from abenext_connect.finance import statement_reconcile as r
from abenext_connect.intelligence.draft_policy import empty_review
from abenext_connect.intelligence.approval_policy import validate

def sample(kind="Bank Statement"):
    p=empty_review(kind)
    p["fields"].update({"Institution":"Test Bank","Account Last Four":"1234","Period Start":"2026-12-01",
        "Period End":"2026-12-31","Currency":"USD","Opening Balance":"100","Closing Balance":"120"})
    if kind=="Bank Statement":
        p["rows"]=[{"Date":"2026-12-01","Description":"Receipt","Reference":"A","Withdrawal":"","Deposit":"30","Balance":"130","QuickBooks Account":"","Match Status":""},
                   {"Date":"2026-12-02","Description":"Fee","Reference":"B","Withdrawal":"10","Deposit":"","Balance":"120","QuickBooks Account":"","Match Status":""}]
    else:
        p["rows"]=[{"Date":"2026-12-01","Description":"Charge","Reference":"A","Charge":"30","Credit/Payment":"","QuickBooks Account":"","Match Status":""},
                   {"Date":"2026-12-02","Description":"Payment","Reference":"B","Charge":"","Credit/Payment":"10","QuickBooks Account":"","Match Status":""}]
    return p

class StatementTests(unittest.TestCase):
    def test_balances(self):
        for kind in r.KINDS:
            s=r.statement(sample(kind))
            self.assertTrue(s["balanced"])
            self.assertEqual(s["calculated_closing"],"120.00")
        p=sample();p["rows"][0]["Balance"]="129"
        self.assertFalse(r.statement(p)["balanced"])
        with self.assertRaises(ValueError):
            validate(p,"cfg","a"*64,"Administrator")

    def test_invalid(self):
        p=sample();p["rows"][0]["Withdrawal"]="1"
        with self.assertRaises(ValueError):
            r.statement(p)
        p=sample();p["fields"]["Opening Balance"]="1,000"
        with self.assertRaises(ValueError):
            r.statement(p)

    def test_candidates(self):
        s=r.statement(sample())
        csv="TxnID,AccountListID,Date,Currency,Reference,Amount\n80000-1,80000-A,2026-12-01,USD,A,30\n80000-2,80000-A,2026-12-02,USD,B,-10"
        register=r.parse_register(csv,"80000-A","USD")
        result=r.compare(s,register)
        self.assertEqual(result["counts"],{"Unique reference candidate":2})
        self.assertFalse(result["posting_enabled"])
        s["movements"].append(dict(s["movements"][0],row=3))
        self.assertEqual(r.compare(s,register)["counts"]["Competing candidate"],2)
        with self.assertRaises(ValueError):
            r.parse_register(csv,"80000-B","USD")

    def test_online_register_ids(self):
        csv = "TxnID,AccountListID,Date,Currency,Reference,Amount\n1,2,2026-12-01,USD,A,30"
        rows = r.parse_register(csv, "2", "USD", "Online")
        self.assertEqual(rows[0]["txn_id"], "1")
        self.assertEqual(rows[0]["amount"], "30.00")
        for provider, account in (("Desktop", "2"), ("Online", "3"), ("Other", "2")):
            with self.assertRaises(ValueError):
                r.parse_register(csv, account, "USD", provider)
