import unittest
from xml.etree import ElementTree as ET
from abenext_connect.finance.master_preview import canonical_file, start, summarize


class MasterPreviewTests(unittest.TestCase):
    def test_company_path(self):
        self.assertEqual(canonical_file(r"C:\Books\Example.QBW"), canonical_file(r"c:\books\example.qbw"))
        for bad in ("Example.QBW", "C:Example.QBW", "https://example.com/a.qbw", "C:\\Books\\Example.txt"):
            with self.assertRaises(ValueError):
                canonical_file(bad)

    def test_read_only_page(self):
        root = ET.fromstring(start("Customer", "R1"))
        self.assertEqual(root[0][0].tag, "CustomerQueryRq")
        self.assertEqual(root[0][0].findtext("MaxReturned"), "20")

    def test_summary_does_not_return_contacts(self):
        xml = '<QBXML><QBXMLMsgsRs><CustomerQueryRs requestID="R1" statusCode="0"><CustomerRet><ListID>80000-1</ListID><Name>Example</Name><Email>example@example.com</Email></CustomerRet></CustomerQueryRs></QBXMLMsgsRs></QBXML>'
        result = summarize(xml, "Customer", "R1")
        self.assertEqual(result["names"], ["Example"])
        self.assertNotIn("email", result)
