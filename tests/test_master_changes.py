import unittest
from dataclasses import replace
from xml.etree import ElementTree as ET

from abenext_connect.finance.master_changes import (
    CompanyScope, MasterIdentity, approve, prepare_change, preflight_query,
    reject, submit,
)


class MasterChangeTests(unittest.TestCase):
    def setUp(self):
        self.scope = CompanyScope("mapping-a", "company-a")
        self.other = CompanyScope("mapping-b", "company-b")

    def draft(self, **kw):
        data = dict(requested_by="requester", name="Example")
        data.update(kw)
        return prepare_change(self.scope, "Customer", "Add", "R1", **data)

    def approved(self):
        return approve(submit(self.draft(), actor="requester", scope=self.scope),
                       actor="reviewer", scope=self.scope)

    def test_add_preflight_is_read_only(self):
        change = self.approved()
        req = ET.fromstring(preflight_query(change, scope=self.scope, ref="P1"))[0][0]
        self.assertEqual(req.tag, "CustomerQueryRq")
        self.assertEqual(req.findtext("FullName"), "Example")

    def test_self_approval_denied(self):
        change = submit(self.draft(), actor="requester", scope=self.scope)
        with self.assertRaises(ValueError):
            approve(change, actor="requester", scope=self.scope)

    def test_wrong_company_denied(self):
        with self.assertRaises(ValueError):
            preflight_query(self.approved(), scope=self.other, ref="P1")

    def test_changed_content_invalidates_approval(self):
        change = replace(self.approved(), name="Edited")
        with self.assertRaises(ValueError):
            preflight_query(change, scope=self.scope, ref="P1")

    def test_reject_invalidates_approval(self):
        change = reject(self.approved(), actor="reviewer", scope=self.scope)
        with self.assertRaises(ValueError):
            preflight_query(change, scope=self.scope, ref="P1")

    def test_mod_requires_source(self):
        with self.assertRaises(ValueError):
            prepare_change(self.scope, "Vendor", "Mod", "R1",
                           requested_by="requester", name="Vendor")

    def test_mod_preflight_exact_identity(self):
        identity = MasterIdentity(self.scope, "Vendor", "80000-1", "123", "Old")
        draft = prepare_change(self.scope, "Vendor", "Mod", "R1",
                               requested_by="requester", name="New", source=identity)
        change = approve(submit(draft, actor="requester", scope=self.scope),
                         actor="reviewer", scope=self.scope)
        req = ET.fromstring(preflight_query(change, scope=self.scope, ref="P1"))[0][0]
        self.assertEqual(req.tag, "VendorQueryRq")
        self.assertEqual(req.findtext("ListID"), "80000-1")

    def test_mod_wrong_company(self):
        identity = MasterIdentity(self.other, "Vendor", "80000-1", "123", "Old")
        with self.assertRaises(ValueError):
            prepare_change(self.scope, "Vendor", "Mod", "R1",
                           requested_by="requester", name="New", source=identity)

    def test_account_type_required(self):
        with self.assertRaises(ValueError):
            prepare_change(self.scope, "Account", "Add", "R1",
                           requested_by="requester", name="Account")

    def test_service_income_account(self):
        account = MasterIdentity(self.scope, "Account", "80000-1", "123",
                                 "Income", account_type="Income")
        change = prepare_change(self.scope, "ItemService", "Add", "R1",
                                requested_by="requester", name="Service",
                                income_account=account, sales_price="12.50")
        self.assertEqual(change.sales_price, "12.50")
        for invalid in (replace(account, scope=self.other),
                        replace(account, active=False),
                        replace(account, account_type="Expense")):
            with self.subTest(account=invalid), self.assertRaises(ValueError):
                prepare_change(self.scope, "ItemService", "Add", "R1",
                               requested_by="requester", name="Service",
                               income_account=invalid, sales_price="12.50")

    def test_service_price_validation(self):
        account = MasterIdentity(self.scope, "Account", "80000-1", "123",
                                 "Income", account_type="OtherIncome")
        for price in ("NaN", "-1", "1.001", "100000000", None):
            with self.subTest(price=price), self.assertRaises(ValueError):
                prepare_change(self.scope, "ItemService", "Add", "R1",
                               requested_by="requester", name="Service",
                               income_account=account, sales_price=price)
