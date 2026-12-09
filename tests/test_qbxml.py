import unittest
from xml.etree import ElementTree as ET

from abenext_connect.finance.qbxml import parse_query, query


def response(kind="Customer", body="", ref="R1", attrs='statusCode="0"'):
    return (f'<QBXML><QBXMLMsgsRs><{kind}QueryRs requestID="{ref}" {attrs}>'
            f'{body}</{kind}QueryRs></QBXMLMsgsRs></QBXML>')


def record(kind="Customer", extra=""):
    return (f'<{kind}Ret><ListID>80000-1</ListID><EditSequence>123</EditSequence>'
            f'<Name>Example</Name>{extra}</{kind}Ret>')


class MasterProtocolTests(unittest.TestCase):
    def test_all_query_kinds(self):
        for kind in ("Customer", "Vendor", "Account", "ItemService"):
            with self.subTest(kind=kind):
                req = ET.fromstring(query(kind, "R1", iterator="Start", limit=25))[0][0]
                self.assertEqual(req.tag, kind + "QueryRq")
                self.assertEqual(req.findtext("MaxReturned"), "25")
                self.assertEqual(req.get("iterator"), None if kind=="Account" else "Start")

    def test_escaped_name(self):
        req = ET.fromstring(query("Customer", "R1", full_name="A & B"))[0][0]
        self.assertEqual(req.findtext("FullName"), "A & B")

    def test_query_modes(self):
        for kwargs in ({}, {"list_id": "80000-1", "full_name": "X"},
                       {"iterator": "Continue"}, {"iterator": "Start", "limit": 101},
                       {"iterator": "Start", "iterator_id": "12345"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                query("Customer", "R1", **kwargs)

    def test_reject_non_master_kind(self):
        with self.assertRaises(ValueError):
            query("Invoice", "R1", iterator="Start")

    def test_customer_response(self):
        result = parse_query(response(body=record()), "Customer", "R1")
        self.assertTrue(result["ok"])
        self.assertEqual(result["records"][0]["name"], "Example")

    def test_duplicate_identity(self):
        with self.assertRaises(ValueError):
            parse_query(response(body=record() * 2), "Customer", "R1")

    def test_reference_mismatch(self):
        with self.assertRaises(ValueError):
            parse_query(response(ref="R2"), "Customer", "R1")

    def test_dtd_rejected(self):
        with self.assertRaises(ValueError):
            parse_query('<!DOCTYPE QBXML [<!ENTITY x "bad">]>' + response(), "Customer", "R1")

    def test_iterator_required(self):
        with self.assertRaises(ValueError):
            parse_query(response(attrs='statusCode="0" iteratorRemainingCount="1"'), "Customer", "R1")

    def test_failed_query_no_records(self):
        result = parse_query(response(body=record(), attrs='statusCode="500"'), "Customer", "R1")
        self.assertFalse(result["ok"])
        self.assertEqual(result["records"], [])

    def test_service_price(self):
        xml = response("ItemService", record("ItemService",
            "<SalesOrPurchase><Price>12.50</Price><AccountRef><FullName>Income</FullName></AccountRef></SalesOrPurchase>"))
        row = parse_query(xml, "ItemService", "R1")["records"][0]
        self.assertEqual(row["sales_price"], "12.50")
        self.assertEqual(row["income_account"], "Income")

    def test_service_percentage_skipped(self):
        xml = response("ItemService", record("ItemService",
            "<SalesOrPurchase><PricePercent>10</PricePercent></SalesOrPurchase>"))
        result = parse_query(xml, "ItemService", "R1")
        self.assertEqual(result["skipped_percent"], 1)
        self.assertEqual(result["records"], [])
