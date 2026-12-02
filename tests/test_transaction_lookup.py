import unittest
from xml.etree import ElementTree as ET
from abenext_connect.finance import transaction_lookup as q

REF="a"*32
TARGET={"kind":"Sales Invoice","party":"80000-1","reference":"INV-1"}

def response(rows="",code="0",ref=REF):
    return f'<QBXML><QBXMLMsgsRs><InvoiceQueryRs requestID="{ref}" statusCode="{code}">{rows}</InvoiceQueryRs></QBXMLMsgsRs></QBXML>'

def row(party="80000-1"):
    return f'<InvoiceRet><TxnID>80000-9</TxnID><CustomerRef><ListID>{party}</ListID></CustomerRef><RefNumber>INV-1</RefNumber><TxnDate>2026-12-01</TxnDate></InvoiceRet>'

class LookupTests(unittest.TestCase):
    def test_query(self):
        node=ET.fromstring(q.query(TARGET,REF))[0][0]
        self.assertEqual(node.tag,"InvoiceQueryRq")
        self.assertEqual(node.findtext("RefNumber"),"INV-1")
        self.assertEqual(ET.fromstring(q.query(dict(TARGET,kind="Vendor Bill"),REF))[0][0].tag,"BillQueryRq")

    def test_existing(self):
        self.assertEqual(q.parse(TARGET,response(row()),REF)["outcome"],"Existing transaction found")
        self.assertFalse(q.parse(TARGET,response(row()),REF)["posting_enabled"])

    def test_other_and_empty(self):
        self.assertEqual(q.parse(TARGET,response(row("80000-2")),REF)["other_party_count"],1)
        self.assertEqual(q.parse(TARGET,response(code="500"),REF)["outcome"],"No match reported")

    def test_fail_closed(self):
        for xml in (response(row(),ref="b"*32),response(row()+row()),response(code="1")):
            with self.assertRaises(ValueError):
                q.parse(TARGET,xml,REF)
