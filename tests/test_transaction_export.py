import unittest
from xml.etree import ElementTree as ET
from abenext_connect.finance import transaction_export as e
from abenext_connect.intelligence.draft_policy import empty_review

REF="a"*32

def payload(kind="Sales Invoice"):
    p=empty_review(kind)
    p["fields"].update({"Reference":"INV-1","Date":"2026-12-01","Due Date":"2026-12-31","Party":"80000-1",
                        "Currency":"USD","Total":"20.00","Subtotal":"20","Tax":"0"})
    p["rows"]=[{"Description":"Test","Quantity":"2","Rate":"10","Amount":"20","QuickBooks Item/Account":"80000-2"}]
    return p

class ExportTests(unittest.TestCase):
    def test_invoice_and_bill(self):
        for kind,operation,line,rate in (("Sales Invoice","InvoiceAdd","InvoiceLineAdd","Rate"),("Vendor Bill","BillAdd","ItemLineAdd","Cost")):
            candidate=e.prepare(payload(kind),"cfg","b"*64,"Administrator",REF)
            obj=ET.fromstring(candidate["xml"])[0][0][0]
            self.assertEqual(obj.tag,operation)
            self.assertEqual(obj.findtext(line+"/"+rate),"10.00")
            self.assertEqual(obj.findtext(line+"/Amount"),"20.00")
            self.assertFalse(candidate["dispatch_enabled"])

    def test_reject_tax_and_total(self):
        p=payload();p["fields"]["Tax"]="2"
        with self.assertRaises(ValueError):
            e.prepare(p,"cfg","b"*64,"Administrator",REF)
        p["fields"]["Tax"]="0";p["fields"]["Total"]="22"
        with self.assertRaises(ValueError):
            e.prepare(p,"cfg","b"*64,"Administrator",REF)

    def test_lookup_gate(self):
        result={"outcome":"No match reported","matches":[],"other_party_count":0,"posting_enabled":False}
        self.assertTrue(e.no_match(result))
        result["other_party_count"]=1
        self.assertFalse(e.no_match(result))

    def test_ack(self):
        c=e.prepare(payload(),"cfg","b"*64,"Administrator",REF)
        xml=f'<QBXML><QBXMLMsgsRs><InvoiceAddRs requestID="{REF}" statusCode="0"><InvoiceRet><TxnID>80000-9</TxnID><EditSequence>123</EditSequence><CustomerRef><ListID>80000-1</ListID></CustomerRef><RefNumber>INV-1</RefNumber><TxnDate>2026-12-01</TxnDate><Subtotal>20.00</Subtotal><SalesTaxTotal>0.00</SalesTaxTotal></InvoiceRet></InvoiceAddRs></QBXMLMsgsRs></QBXML>'
        self.assertTrue(e.inspect_acknowledgement(xml,c)["requires_reconciliation"])
        with self.assertRaises(ValueError):
            e.inspect_acknowledgement(xml.replace("20.00","21.00"),c)
