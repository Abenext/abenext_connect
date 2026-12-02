import unittest
from abenext_connect.finance import online_review as r
from abenext_connect.intelligence.draft_policy import empty_review

class OnlineReviewTests(unittest.TestCase):
    def sample(self,kind):
        p=empty_review(kind)
        p["fields"].update({"Reference":"INV-1","Date":"2026-12-01","Party":"1","Currency":"USD","Subtotal":"10","Tax":"0","Total":"10"})
        p["rows"]=[{"Description":"Work","Quantity":"2","Rate":"5","Amount":"10","QuickBooks Item/Account":"2"}]
        records=[{"kind":"Customer" if kind=="Sales Invoice" else "Vendor","id":"1","active":True},
                 {"kind":"Item","id":"2","active":True,"type":"Service"}]
        return p,records

    def test_candidates(self):
        for kind,entity,detail in (("Sales Invoice","Invoice","SalesItemLineDetail"),("Vendor Bill","Bill","ItemBasedExpenseLineDetail")):
            p,rows=self.sample(kind)
            c=r.prepare(p,"cfg","a"*64,"Administrator",rows)
            self.assertEqual(c["entity"],entity)
            self.assertEqual(c["body"]["Line"][0]["DetailType"],detail)
            self.assertFalse(c["dispatch_enabled"])
            self.assertEqual(r.duplicate_result({"QueryResponse":{}},c)["matches"],[])
            self.assertEqual(r.duplicate_result({"QueryResponse":{entity:[{"Id":"42","DocNumber":"INV-1"}]}},c)["matches"],["42"])

    def test_reject(self):
        p,rows=self.sample("Sales Invoice")
        rows[1]["type"]="Inventory"
        with self.assertRaises(ValueError):r.prepare(p,"cfg","a"*64,"Administrator",rows)
        p,rows=self.sample("Sales Invoice")
        p["fields"]["Reference"]="bad'query"
        with self.assertRaises(ValueError):r.prepare(p,"cfg","a"*64,"Administrator",rows)
