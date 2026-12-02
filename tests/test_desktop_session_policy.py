import unittest
from abenext_connect.finance import desktop_session_policy as p

class DesktopSessionPolicyTests(unittest.TestCase):
    ref="a"*32
    def wrap(self,kind,body):
        return '<QBXML><QBXMLMsgsRs><'+kind+'QueryRs requestID="'+self.ref+'" statusCode="0">'+body+'</'+kind+'QueryRs></QBXMLMsgsRs></QBXML>'
    def test_preferences(self):
        xml=self.wrap("Preferences","<PreferencesRet><SalesTaxPreferences><IsUsingSalesTax>false</IsUsingSalesTax></SalesTaxPreferences><MultiCurrencyPreferences><IsMultiCurrencyOn>false</IsMultiCurrencyOn></MultiCurrencyPreferences><AccountingPreferences><IsUsingClassTracking>false</IsUsingClassTracking></AccountingPreferences></PreferencesRet>")
        self.assertTrue(p.preferences(self.ref,xml))
        with self.assertRaises(ValueError):p.preferences(self.ref,xml.replace("false","true",1))
    def test_item_account(self):
        xml=self.wrap("ItemService","<ItemServiceRet><ListID>80000-1</ListID><IsActive>true</IsActive><SalesOrPurchase><AccountRef><ListID>80000-2</ListID></AccountRef></SalesOrPurchase></ItemServiceRet>")
        self.assertEqual(p.item(self.ref,xml,"80000-1"),"80000-2")
        with self.assertRaises(ValueError):p.item(self.ref,xml,"80000-3")
        self.assertIn("<ListID>80000-1</ListID>",p.query("Customer",self.ref,"80000-1"))
    def test_unsupported(self):
        with self.assertRaises(ValueError):p.identities({"operation":"BillAdd","currency":"PKR"})

    def test_vendor_bill_preflight(self):
        xml=self.wrap("Vendor","<VendorRet><ListID>80000-1</ListID><IsActive>true</IsActive></VendorRet>")
        self.assertTrue(p.customer(self.ref,xml,"80000-1",bill=True))
        self.assertIn("<AccountType>AccountsPayable</AccountType>",p.query("Account",self.ref,bill=True))
        item=self.wrap("ItemService","<ItemServiceRet><ListID>80000-1</ListID><IsActive>true</IsActive><SalesAndPurchase><IncomeAccountRef><ListID>80000-2</ListID></IncomeAccountRef><ExpenseAccountRef><ListID>80000-3</ListID></ExpenseAccountRef></SalesAndPurchase></ItemServiceRet>")
        self.assertEqual(p.item(self.ref,item,"80000-1",bill=True),"80000-3")
        expense=self.wrap("Account","<AccountRet><ListID>80000-3</ListID><IsActive>true</IsActive><AccountType>Expense</AccountType></AccountRet>")
        self.assertTrue(p.income(self.ref,expense,"80000-3",bill=True))
        with self.assertRaises(ValueError):p.income(self.ref,expense,"80000-3")
