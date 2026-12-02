import unittest
from abenext_connect.customer_scope import allows_document,key,code


class CustomerScopeTests(unittest.TestCase):
    def setUp(self):
        self.customer={"name":"c1","enabled":1}
        self.company={"name":"co1","customer":"c1","configuration":"cfg1","enabled":1}
        self.member={"name":"m1","member":"client@example.test","customer":"c1","company_scope":"co1","enabled":1}
        self.grant={"name":"g1","membership":"m1","customer":"c1","company_scope":"co1","draft":"d1","source_digest":"digest","configuration_revision":"r1","enabled":1}
        self.draft={"name":"d1","configuration":"cfg1","content_digest":"digest","configuration_revision":"r1","review_status":"Approved for review"}

    def allowed(self, actor="client@example.test",revision="r1",enabled=True):
        return allows_document(actor,self.customer,self.company,self.member,self.grant,self.draft,revision,enabled)

    def test_exact_scope(self):
        self.assertTrue(self.allowed())
        self.assertFalse(self.allowed("other@example.test"))
        self.assertFalse(self.allowed("Guest"))
        self.assertFalse(self.allowed(revision="r2"))
        self.assertFalse(self.allowed(enabled=False))

    def test_cross_customer(self):
        self.grant["customer"]="c2"
        self.assertFalse(self.allowed())

    def test_cross_company(self):
        self.draft["configuration"]="cfg2"
        self.assertFalse(self.allowed())

    def test_revoked_and_changed(self):
        self.member["enabled"]=0
        self.assertFalse(self.allowed())
        self.member["enabled"]=1
        self.draft["content_digest"]="new"
        self.assertFalse(self.allowed())

    def test_review_status(self):
        self.draft["review_status"]="Draft"
        self.assertFalse(self.allowed())

    def test_identifiers(self):
        self.assertNotEqual(key("company","a"),key("customer","a"))
        self.assertEqual(code("abenext"),"abenext")
        with self.assertRaises(ValueError):
            code("https://example.com")
