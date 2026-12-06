import unittest
from copy import deepcopy
from abenext_connect.intelligence.statement_mapping import suggest_accounts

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
