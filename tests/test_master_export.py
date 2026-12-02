import unittest
from xml.etree import ElementTree as ET
from abenext_connect.finance.master_changes import (
    CompanyScope, MasterIdentity, approve, prepare_change, submit,
)
from abenext_connect.finance.master_export import prepare_write, acknowledge_write


def response(kind, operation="Query", ref="P1", code="0", body=""):
    return (f'<QBXML><QBXMLMsgsRs><{kind}{operation}Rs requestID="{ref}" statusCode="{code}">'
            f'{body}</{kind}{operation}Rs></QBXMLMsgsRs></QBXML>')


def record(kind, extra="", sequence="123"):
    return (f'<{kind}Ret><ListID>80000-1</ListID><EditSequence>{sequence}</EditSequence>'
            f'<Name>Example</Name>{extra}</{kind}Ret>')


class ExportTests(unittest.TestCase):
    scope = CompanyScope("mapping", "company")

    def change(self, kind="Customer", operation="Add", **kw):
        draft = prepare_change(self.scope, kind, operation, "R1",
                               requested_by="alice", name="Example", **kw)
        return approve(submit(draft, actor="alice", scope=self.scope), actor="bob", scope=self.scope)

    def build(self, change, xml, **kw):
        return ET.fromstring(prepare_write(change, scope=self.scope, preflight_xml=xml,
                                            preflight_ref="P1", write_ref="W1", **kw))[0][0]

    def test_add_after_exact_no_match(self):
        req = self.build(self.change(), response("Customer", code="500"))
        self.assertEqual(req.tag, "CustomerAddRq")
        self.assertEqual(req[0].findtext("Name"), "Example")

    def test_existing_blocks_add(self):
        with self.assertRaises(ValueError):
            self.build(self.change(), response("Customer", body=record("Customer")))

    def test_other_error_blocks_add(self):
        with self.assertRaises(ValueError):
            self.build(self.change(), response("Customer", code="1000"))

    def test_mod_checks_edit_sequence(self):
        identity = MasterIdentity(self.scope, "Vendor", "80000-1", "123", "Example")
        change = self.change("Vendor", "Mod", source=identity)
        req = self.build(change, response("Vendor", body=record("Vendor")))
        self.assertEqual(req[0].findtext("EditSequence"), "123")
        with self.assertRaises(ValueError):
            self.build(change, response("Vendor", body=record("Vendor", sequence="456")))

    def test_service_account_lookup(self):
        account = MasterIdentity(self.scope, "Account", "80000-1", "123", "Income", account_type="Income")
        change = self.change("ItemService", income_account=account, sales_price="10.50")
        account_xml = response("Account", ref="A1", body=record("Account", "<AccountType>Income</AccountType>"))
        req = self.build(change, response("ItemService", code="500"), income_xml=account_xml, income_ref="A1")
        self.assertEqual(req[0].findtext("SalesOrPurchase/AccountRef/ListID"), "80000-1")

    def test_ack_requires_identity(self):
        change = self.change()
        self.assertEqual(acknowledge_write(response("Customer", "Add", "W1", body=record("Customer")), change, "W1")["list_id"], "80000-1")
        with self.assertRaises(ValueError):
            acknowledge_write(response("Customer", "Add", "W1"), change, "W1")
