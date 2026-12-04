import unittest
from xml.etree import ElementTree as ET
from abenext_connect.finance import desktop_probe_protocol as p


class DesktopProbeTests(unittest.TestCase):
    ref = "a" * 32

    def test_qwc_read_only(self):
        xml = p.qwc("https://test.example", "abc", "00000000-0000-0000-0000-000000000001",
                    "00000000-0000-0000-0000-000000000002", "A & B")
        root = ET.fromstring(xml)
        self.assertEqual(root.findtext("IsReadOnly"), "true")
        self.assertIsNone(root.find("Scheduler"))
        self.assertIsNone(root.find("Password"))

    def test_qwc_metadata_registration_permission(self):
        xml = p.qwc("https://test.example", "abc", "00000000-0000-0000-0000-000000000001",
                    "00000000-0000-0000-0000-000000000002", "Diagnostic", registration_write=True)
        self.assertEqual(ET.fromstring(xml).findtext("IsReadOnly"), "false")
        self.assertIsNone(ET.fromstring(xml).find("Scheduler"))

    def test_scheduled_registration_metadata_permission(self):
        xml = p.qwc("https://test.example", "abc", "00000000-0000-0000-0000-000000000001",
                    "00000000-0000-0000-0000-000000000002", "Scheduled diagnostic",
                    interval_minutes=15, registration_write=True)
        root = ET.fromstring(xml)
        self.assertEqual(root.findtext("IsReadOnly"), "false")
        self.assertEqual(root.findtext("Scheduler/RunEveryNMinutes"), "15")
        self.assertIsNone(root.find("Password"))

    def test_diagnostic_outbound_queries_only(self):
        query = p.company_query(self.ref, "13", "0")
        self.assertEqual(p.require_query_only(query), query)
        self.assertEqual(p.require_query_only(""), "")
        for tag in ("InvoiceAddRq", "DataExtDefAddRq", "CustomerModRq", "TxnDelRq"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                p.require_query_only(f'<QBXML><QBXMLMsgsRq><{tag}/></QBXMLMsgsRq></QBXML>')

    def test_https_required(self):
        with self.assertRaises(ValueError):
            p.qwc("http://test.example", "u", "", "", "")

    def test_query_only(self):
        root = ET.fromstring(p.company_query(self.ref, "13", "0"))
        self.assertEqual(root[0][0].tag, "CompanyQueryRq")

    def test_name_check(self):
        xml = f'<QBXML><QBXMLMsgsRs><CompanyQueryRs requestID="{self.ref}" statusCode="0"><CompanyRet><CompanyName>Example</CompanyName></CompanyRet></CompanyQueryRs></QBXMLMsgsRs></QBXML>'
        self.assertTrue(p.company_matches(xml, self.ref, "example"))
        self.assertFalse(p.company_matches(xml, self.ref, "Other"))
        with self.assertRaises(ValueError):
            p.company_matches(xml, "b" * 32, "Example")

    def test_soap_auth(self):
        xml = f'<s:Envelope xmlns:s="{p.SOAP}"><s:Body><authenticate xmlns="{p.NS}"><strUserName>abc</strUserName><strPassword>secret</strPassword></authenticate></s:Body></s:Envelope>'
        ns, op, args = p.parse_soap(xml.encode())
        self.assertEqual(op, "authenticate")
        self.assertEqual(args["strUserName"], "abc")
        root = ET.fromstring(p.soap_response(ns, op, ["ticket", ""]))
        self.assertEqual(len(root[0][0][0]), 2)

    def test_dtd_rejected(self):
        with self.assertRaises(ValueError):
            p.safe_xml(b'<!DOCTYPE x [<!ENTITY y "z">]><x/>')
