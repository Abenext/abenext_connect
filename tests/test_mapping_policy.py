import unittest
from abenext_connect.intelligence import mapping_policy as m

class MappingTests(unittest.TestCase):
    def test_exact_and_ambiguous(self):
        rows=[{"kind":"Customer","id":"1","name":"ABC Co","active":True},
              {"kind":"Customer","id":"2","name":"abc co","active":True},
              {"kind":"Customer","id":"3","name":"Other","active":False}]
        self.assertEqual(m.candidates(rows,"Customer","ABC CO","Online")["status"],"Ambiguous")
        self.assertEqual(m.candidates(rows,"Customer","1","Online")["matches"][0]["id"],"1")
        self.assertEqual(m.candidates(rows,"Customer","Other","Online")["status"],"No exact candidate")
        self.assertEqual(m.candidates(rows,"Customer","ABC","Online")["status"],"No exact candidate")

    def test_invoice_no_auto_mapping(self):
        records=[{"kind":"Customer","list_id":"12345","name":"ABC","active":True},
                 {"kind":"Item","list_id":"54321","name":"Work","subtype":"ItemService","active":True}]
        payload={"kind":"Sales Invoice","fields":{"Party":"ABC"},"rows":[{"Description":"Work","QuickBooks Item/Account":""}]}
        result=m.suggest(payload,records,"Desktop")
        self.assertEqual(result["suggestions"][1]["matches"][0]["id"],"54321")
        self.assertEqual(payload["rows"][0]["QuickBooks Item/Account"],"")
        self.assertFalse(result["posting_enabled"])
        self.assertFalse(result["external_ai_used"])

    def test_no_account_guess(self):
        records=[{"kind":"Account","id":"1","name":"Shop","active":True,"type":"Expense"}]
        result=m.suggest({"kind":"Bank Statement","fields":{},"rows":[{"Description":"Shop","QuickBooks Account":""}]},records,"Online")
        self.assertEqual(result["suggestions"][0]["status"],"Missing input")
