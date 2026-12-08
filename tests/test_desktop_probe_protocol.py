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


    def test_bounded_desktop_bank_queries(self):
        for entity in p.BANK_ENTITIES:
            xml=p.bank_query(entity,self.ref,"2026-03-01","2026-03-31")
            request=ET.fromstring(xml)[0][0]
            self.assertEqual(request.tag,entity+"QueryRq")
            self.assertEqual(request.findtext("MaxReturned"),"100")
            self.assertEqual(request.findtext("TxnDateRangeFilter/FromTxnDate"),"2026-03-01")
            self.assertEqual(p.require_query_only(xml),xml)
        for entity,start,end in (("Invoice","2026-03-01","2026-03-31"),("Check","2026-01-01","2026-05-01")):
            with self.assertRaises(ValueError):
                p.bank_query(entity,self.ref,start,end)

    def test_desktop_bank_response_scopes_direction_and_currency(self):
        for entity,account_tag,amount_tag,amount in (("Check","AccountRef","Amount","-10.00"),("Deposit","DepositToAccountRef","DepositTotal","10.00")):
            record=f'<{entity}Ret><TxnID>80000-1</TxnID><TxnDate>2026-03-01</TxnDate><{account_tag}><ListID>80000-A</ListID></{account_tag}><CurrencyRef><FullName>US Dollar</FullName></CurrencyRef><{amount_tag}>10.00</{amount_tag}></{entity}Ret>'
            xml=f'<QBXML><QBXMLMsgsRs><{entity}QueryRs requestID="{self.ref}" statusCode="0">{record}</{entity}QueryRs></QBXMLMsgsRs></QBXML>'
            def parse(value):
                return p.bank_response(value,entity,self.ref,"80000-A","USD","2026-03-01","2026-03-31")
            self.assertEqual(parse(xml)["rows"][0]["amount"],amount)
            self.assertEqual(parse(xml.replace("80000-A","80000-B"))["rows"],[])
            self.assertEqual(parse(xml.replace("US Dollar","Canadian Dollar"))["excluded_currency"],1)
            self.assertEqual(parse(xml.replace("<FullName>US Dollar</FullName>",""))["excluded_currency"],1)
            self.assertEqual(parse(xml.replace(">10.00<",">0.00<"))["excluded_zero"],1)
            with self.assertRaises(ValueError):
                parse(xml.replace('statusCode="0"','statusCode="0" iteratorRemainingCount="1"'))
            with self.assertRaises(ValueError):
                parse(xml.replace(self.ref,"b"*32))


    def test_desktop_payment_query_amount_and_account_scope(self):
        for entity,account_tag,amount_tag,amount in (("BillPaymentCheck","BankAccountRef","Amount","-125.00"),("ReceivePayment","DepositToAccountRef","TotalAmount","125.00")):
            query=p.bank_query(entity,self.ref,"2026-03-01","2026-03-31")
            fields=[node.text for node in ET.fromstring(query)[0][0].findall("IncludeRetElement")]
            self.assertIn(account_tag,fields)
            self.assertIn(amount_tag,fields)
            self.assertIn("ExchangeRate",fields)
            record=f'<{entity}Ret><TxnID>80000-1</TxnID><TxnDate>2026-03-01</TxnDate><{account_tag}><ListID>80000-A</ListID></{account_tag}><CurrencyRef><FullName>US Dollar</FullName></CurrencyRef><ExchangeRate>1.000</ExchangeRate><{amount_tag}>125.00</{amount_tag}></{entity}Ret>'
            xml=f'<QBXML><QBXMLMsgsRs><{entity}QueryRs requestID="{self.ref}" statusCode="0">{record}</{entity}QueryRs></QBXMLMsgsRs></QBXML>'
            def parse(value):
                return p.bank_response(value,entity,self.ref,"80000-A","USD","2026-03-01","2026-03-31")
            self.assertEqual(parse(xml)["rows"][0]["amount"],amount)
            self.assertEqual(parse(xml.replace("80000-A","80000-B"))["rows"],[])
            self.assertEqual(parse(xml.replace("1.000","1.25"))["excluded_currency"],1)
            with self.assertRaises(ValueError):
                parse(xml.replace("2026-03-01","2026-04-01"))

    def test_desktop_bank_empty_and_incomplete_response(self):
        xml=f'<QBXML><QBXMLMsgsRs><ReceivePaymentQueryRs requestID="{self.ref}" statusCode="1"/></QBXMLMsgsRs></QBXML>'
        def parse(value):
            return p.bank_response(value,"ReceivePayment",self.ref,"80000-A","USD","2026-03-01","2026-03-31")
        self.assertEqual(parse(xml)["rows"],[])
        for status in ("500","502","1030"):
            with self.assertRaises(ValueError):
                parse(xml.replace('statusCode="1"',f'statusCode="{status}"'))
        self.assertEqual(len(p.BANK_ENTITIES),6)


    def test_simple_transfer_and_journal_bank_candidates(self):
        def parse(entity,record,account="80000-A"):
            xml=f'<QBXML><QBXMLMsgsRs><{entity}QueryRs requestID="{self.ref}" statusCode="0"><{entity}Ret><TxnID>80000-1</TxnID><TxnDate>2026-03-01</TxnDate><CurrencyRef><FullName>US Dollar</FullName></CurrencyRef>{record}</{entity}Ret></{entity}QueryRs></QBXMLMsgsRs></QBXML>'
            return p.bank_response(xml,entity,self.ref,account,"USD","2026-03-01","2026-03-31")
        transfer='<TransferFromAccountRef><ListID>80000-A</ListID></TransferFromAccountRef><TransferToAccountRef><ListID>80000-B</ListID></TransferToAccountRef><Amount>12.50</Amount>'
        self.assertEqual(parse("Transfer",transfer)["rows"][0]["amount"],"-12.50")
        self.assertEqual(parse("Transfer",transfer,"80000-B")["rows"][0]["amount"],"12.50")
        debit='<JournalDebitLine><AccountRef><ListID>80000-A</ListID></AccountRef><Amount>12.50</Amount></JournalDebitLine>'
        credit='<JournalCreditLine><AccountRef><ListID>80000-B</ListID></AccountRef><Amount>12.50</Amount></JournalCreditLine>'
        row=parse("JournalEntry",debit+credit)["rows"][0]
        self.assertEqual(row["amount"],"12.50")
        self.assertEqual(row["counter_account"],"80000-B")
        self.assertEqual(parse("JournalEntry",debit+credit+credit)["rows"],[])
        self.assertEqual(parse("JournalEntry",debit+credit.replace("12.50","15.00"))["rows"],[])
