import unittest
from abenext_connect import portal_policy as p


class PortalTests(unittest.TestCase):
    def setUp(self):
        self.c={"name":"c","enabled":1}
        self.co={"name":"co","customer":"c","configuration":"cfg","enabled":1}
        self.m={"name":"m","customer":"c","company_scope":"co","member":"alice","enabled":1}
        self.f={"name":"f","customer":"c","company_scope":"co","membership":"m","enabled":1,"allow_upload":1}
        self.r={"customer":"c","company_scope":"co","membership":"m","folder":"f","submitted_by":"alice"}

    def test_membership(self):
        self.assertTrue(p.member_allowed("alice",self.c,self.co,self.m,True))
        for actor in ("bob","Guest","Administrator"):
            self.assertFalse(p.member_allowed(actor,self.c,self.co,self.m,True))
        self.co["customer"]="other"
        self.assertFalse(p.member_allowed("alice",self.c,self.co,self.m,True))

    def test_folder(self):
        self.assertTrue(p.folder_allowed(self.f,self.c,self.co,self.m,upload=True))
        self.f["allow_upload"]=0
        self.assertFalse(p.folder_allowed(self.f,self.c,self.co,self.m,upload=True))
        self.assertTrue(p.folder_allowed(self.f,self.c,self.co,self.m))
        self.f["membership"]="other"
        self.assertFalse(p.folder_allowed(self.f,self.c,self.co,self.m))

    def test_receipts(self):
        self.assertTrue(p.receipt_allowed(self.r,"alice",self.c,self.co,self.m,self.f))
        self.assertFalse(p.receipt_allowed(self.r,"bob",self.c,self.co,self.m,self.f))
        self.f["enabled"]=0
        self.assertFalse(p.receipt_allowed(self.r,"alice",self.c,self.co,self.m,self.f))

    def test_validation(self):
        self.assertEqual(p.offset("25"),25)
        self.assertEqual(p.folder_name("Invoices"),"Invoices")
        for x in (-1,True,"-1","99999"):
            with self.assertRaises(ValueError):p.offset(x)
        with self.assertRaises(ValueError):p.folder_name("../secret")
