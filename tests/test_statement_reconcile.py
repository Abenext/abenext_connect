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


    def test_section_order_without_running_balances(self):
        p=sample()
        for row in p["rows"]:
            row["Balance"]=""
        p["rows"].reverse()
        result=r.statement(p)
        self.assertTrue(result["balanced"])
        self.assertEqual(result["movements"][0]["date"],"2026-12-02")
        p=sample()
        p["rows"].reverse()
        with self.assertRaises(ValueError):
            r.statement(p)

    def test_extended_register_counter_account_is_review_only(self):
        s=r.statement(sample())
        csv="TxnID,AccountListID,Date,Currency,Reference,Amount,Description,CounterAccountListID\n80000-1,80000-A,2026-12-01,USD,A,30,Receipt,80000-C\n80000-2,80000-A,2026-12-02,USD,B,-10,Fee,80000-F"
        rows=r.parse_register(csv,"80000-A","USD")
        result=r.compare(s,rows,{"80000-C":"Sales receipts"})
        self.assertEqual(result["rows"][0]["counter_account_candidate"]["name"],"Sales receipts")
        self.assertNotIn("counter_account_candidate",result["rows"][1])
        self.assertFalse(result["posting_enabled"])
        self.assertFalse(result["provider_verified"])
        s["movements"].append(dict(s["movements"][0],row=3))
        self.assertNotIn("counter_account_candidate",r.compare(s,rows,{"80000-C":"Sales receipts"})["rows"][0])
        with self.assertRaises(ValueError):
            r.parse_register(csv.replace("80000-C","80000-A"),"80000-A","USD")

    def test_description_candidate_never_overrides_conflicting_reference(self):
        s=r.statement(sample())
        rows=[{"txn_id":"80000-1","date":"2026-12-01","amount":"30.00","reference":"DIFFERENT","description":"Receipt","counter_account":"80000-C"}]
        result=r.compare(s,rows,{"80000-C":"Sales receipts"})
        self.assertEqual(result["rows"][0]["status"],"Reference mismatch candidate")
        self.assertNotIn("counter_account_candidate",result["rows"][0])
        rows[0]["reference"]=""
        self.assertEqual(r.compare(s,rows)["rows"][0]["status"],"Unique description candidate")


    def test_legacy_movements_without_description(self):
        summary={"period_start":"2026-12-01","period_end":"2026-12-31",
                 "movements":[{"date":"2026-12-01","amount":"30.00","reference":""}]}
        register=[{"txn_id":"80000-1","date":"2026-12-01","amount":"30.00",
                   "reference":"","description":"Receipt"}]
        self.assertEqual(r.compare(summary,register)["rows"][0]["status"],"Date/amount candidate")
        summary["movements"][0]["description"]=None
        register[0]["description"]=None
        self.assertEqual(r.compare(summary,register)["rows"][0]["status"],"Date/amount candidate")
        summary["movements"][0]["reference"]="A"
        register[0]["reference"]="A"
        self.assertEqual(r.compare(summary,register)["rows"][0]["status"],"Unique reference candidate")
