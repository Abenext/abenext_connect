import unittest
from xml.etree import ElementTree as ET
from abenext_connect.finance import master_import as mi

REF = "a"*32

def xml(kind, rows="", remaining=None, iterator=""):
    attrs = "" if remaining is None else f' iteratorRemainingCount="{remaining}"'
    if iterator:
        attrs += f' iteratorID="{iterator}"'
    return f'<QBXML><QBXMLMsgsRs><{kind}QueryRs requestID="{REF}" statusCode="0"{attrs}>{rows}</{kind}QueryRs></QBXMLMsgsRs></QBXML>'


def row(kind, identity="80000-1", name="Example", edit="123"):
    return f'<{kind}Ret><ListID>{identity}</ListID><EditSequence>{edit}</EditSequence><Name>{name}</Name><IsActive>true</IsActive></{kind}Ret>'


class ImportTests(unittest.TestCase):
    def test_multiple_pages_and_mixed_items(self):
        state = mi.new_state(["Customer", "Item"])
        req = ET.fromstring(mi.request(state, REF))[0][0]
        self.assertEqual(req.findtext("ActiveStatus"), "All")
        mi.consume(state, xml("Customer", row("Customer"), 1, "{ABCD}"), REF)
        req = ET.fromstring(mi.request(state, REF))[0][0]
        self.assertEqual(req.get("iterator"), "Continue")
        self.assertIsNone(req.find("ActiveStatus"))
        mi.consume(state, xml("Customer", row("Customer", "80000-2"), 0), REF)
        mi.consume(state, xml("Item", row("ItemService") + row("ItemInventory", "80000-2"), 0), REF)
        self.assertEqual(mi.summary(state)["counts"], {"Customer": 2, "Item": 2})

    def test_account_non_iterated(self):
        state = mi.new_state(["Account"])
        req = ET.fromstring(mi.request(state, REF))[0][0]
        self.assertIsNone(req.get("iterator"))
        self.assertEqual(req.tag, "AccountQueryRq")
        mi.consume(state, xml("Account", row("Account")), REF)
        self.assertEqual(mi.summary(state)["total"], 1)

    def test_duplicate_fails(self):
        state = mi.new_state(["Vendor"])
        mi.consume(state, xml("Vendor", row("Vendor"), 1, "{ABCD}"), REF)
        with self.assertRaises(ValueError):
            mi.consume(state, xml("Vendor", row("Vendor"), 0), REF)

    def test_limit_and_wrong_ref(self):
        state = mi.new_state(["Vendor"])
        with self.assertRaises(ValueError):
            mi.consume(state, xml("Vendor", row("Vendor"), 2000, "{ABCD}"), REF)
        with self.assertRaises(ValueError):
            mi.consume(state, xml("Vendor", row("Vendor"), 0), "b"*32)

    def test_incomplete_and_comparison(self):
        state = mi.new_state(["Vendor"])
        with self.assertRaises(ValueError):
            mi.summary(state)
        mi.consume(state, xml("Vendor", row("Vendor"), 0), REF)
        previous = state["rows"]
        self.assertEqual(mi.compare(previous, previous)["unchanged"], 1)
        self.assertEqual(mi.compare(previous, [])["missing"], 1)

    def test_snapshot_failure_diagnostic_is_scoped_and_redacted(self):
        state=mi.new_state(["Item"])
        response=f'<QBXML><QBXMLMsgsRs><ItemQueryRs requestID="{REF}" statusCode="3100" statusMessage="private company"/></QBXMLMsgsRs></QBXML>'
        detail=mi.failure_detail(state,"0x80040400",response,REF,ValueError("Master query did not succeed"))
        self.assertIn("Item; HRESULT 0x80040400; QuickBooks status 3100",detail)
        self.assertIn("Master query did not succeed",detail)
        self.assertNotIn("private company",detail)
        detail=mi.failure_detail(state,"",response,"b"*32,ValueError("private account"))
        self.assertNotIn("3100",detail)
        self.assertNotIn("private account",detail)
        self.assertFalse(state["done"])
        self.assertEqual(state["rows"],[])
