import unittest
from abenext_connect.finance import desktop_write_policy as p,transaction_export as e
from abenext_connect.intelligence.draft_policy import empty_review

class DesktopWritePolicyTests(unittest.TestCase):
    def test_readback(self):
        payload=empty_review("Sales Invoice")
        payload["fields"].update({"Reference":"INV-1","Date":"2026-12-01","Due Date":"2026-12-31","Party":"80000-1",
            "Currency":"USD","Total":"20.00","Subtotal":"20","Tax":"0"})
        payload["rows"]=[{"Description":"Test","Quantity":"2","Rate":"10","Amount":"20","QuickBooks Item/Account":"80000-2"}]
        candidate=e.prepare(payload,"cfg","b"*64,"Administrator","a"*32)
        obj='<InvoiceRet><TxnID>80000-9</TxnID><EditSequence>123</EditSequence><CustomerRef><ListID>80000-1</ListID></CustomerRef><RefNumber>INV-1</RefNumber><TxnDate>2026-12-01</TxnDate><DueDate>2026-12-31</DueDate><Subtotal>20.00</Subtotal><SalesTaxTotal>0</SalesTaxTotal><InvoiceLineRet><TxnLineID>1</TxnLineID><ItemRef><ListID>80000-2</ListID></ItemRef><Quantity>2</Quantity><Rate>10</Rate><Amount>20</Amount></InvoiceLineRet></InvoiceRet>'
        def wrap(operation,ref,body):
            return '<QBXML><QBXMLMsgsRs><'+operation+'Rs requestID="'+ref+'" statusCode="0">'+body+'</'+operation+'Rs></QBXMLMsgsRs></QBXML>'
        ack=wrap("InvoiceAdd","a"*32,obj)
        query=wrap("InvoiceQuery","c"*32,obj)
        self.assertIn("<TxnID>80000-9</TxnID>",p.request(candidate,"80000-9","c"*32))
        self.assertTrue(p.inspect(candidate,ack,query,"c"*32,verified_currency="USD")["verified"])
        for invalid in (query.replace("80000-2","80000-3"),query.replace("<Quantity>2","<Quantity>3"),query.replace("<DueDate>2026-12-31","<DueDate>2027-01-01")):
            with self.assertRaises(ValueError):p.inspect(candidate,ack,invalid,"c"*32,verified_currency="USD")
        with self.assertRaises(ValueError):p.inspect(candidate,ack,query,"c"*32,verified_currency="PKR")
