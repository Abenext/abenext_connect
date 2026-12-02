import unittest
from abenext_connect.finance.master_request_policy import prepare
from abenext_connect.finance.master_changes import CompanyScope

class MasterRequestTests(unittest.TestCase):
    def setUp(self):
        self.scope=CompanyScope("cfg","company")
        self.rows=[{"kind":"Customer","list_id":"80000-1","edit_sequence":"123","name":"Existing","active":True,"subtype":"Customer","account_type":""},
                   {"kind":"Account","list_id":"80000-2","edit_sequence":"124","name":"Income","active":True,"subtype":"Account","account_type":"Income"}]
        self.counts={"Customer":1,"Account":1,"Item":0}
    def test_add_and_mod(self):
        result=prepare(self.rows,self.counts,self.scope,"Customer","Add","abc","Administrator","New")
        self.assertFalse(result["dispatch_enabled"])
        result=prepare(self.rows,self.counts,self.scope,"Customer","Mod","abc","Administrator","Renamed",source_id="80000-1")
        self.assertEqual(result["change"]["source"]["edit_sequence"],"123")
    def test_duplicate(self):
        with self.assertRaises(ValueError):prepare(self.rows,self.counts,self.scope,"Customer","Add","abc","Administrator","existing")
    def test_service_add(self):
        result=prepare(self.rows,self.counts,self.scope,"ItemService","Add","abc","Administrator","Service",income_id="80000-2",sales_price="12.00")
        self.assertEqual(result["change"]["sales_price"],"12.00")
        with self.assertRaises(ValueError):prepare(self.rows,self.counts,self.scope,"ItemService","Mod","abc","Administrator","Service",source_id="80000-1",income_id="80000-2",sales_price="12.00")
