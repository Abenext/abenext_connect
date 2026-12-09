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

    def test_account_preview_is_bounded_without_iterator(self):
        req=ET.fromstring(start("Account","R1"))[0][0]
        self.assertEqual(req.tag,"AccountQueryRq")
        self.assertIsNone(req.get("iterator"))
        self.assertEqual(req.findtext("MaxReturned"),"20")

    def test_safe_failure_metadata(self):
        from abenext_connect.finance.master_preview import failure_detail
        response='<QBXML><QBXMLMsgsRs><AccountQueryRs requestID="R1" statusCode="3140" statusMessage="private name"/></QBXMLMsgsRs></QBXML>'
        result=failure_detail("Account","0x80040400",response,"R1")
        self.assertIn("Account",result)
        self.assertIn("3140",result)
        self.assertNotIn("private name",result)
        self.assertNotIn("3140",failure_detail("Account","",response,"R2"))
