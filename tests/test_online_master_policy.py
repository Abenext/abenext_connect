import unittest
from abenext_connect.finance.online_master_policy import prepare
from abenext_connect.finance.master_request_policy import prepare as desktop
from abenext_connect.finance.master_changes import CompanyScope

class OnlineMasterTests(unittest.TestCase):
    def setUp(self):
        self.rows=[{"kind":"Customer","id":"1","sync_token":"0","name":"Existing","active":True,"type":""},
                   {"kind":"Vendor","id":"2","sync_token":"1","name":"Supplier","active":True,"type":""},
                   {"kind":"Account","id":"3","sync_token":"0","name":"Income","active":True,"type":"Income"},
                   {"kind":"Item","id":"4","sync_token":"2","name":"Service","active":True,"type":"Service"}]
        self.counts={"Customer":1,"Vendor":1,"Account":1,"Item":1}
    def test_update(self):
        result=prepare(self.rows,self.counts,"Customer","Mod","New",source_id="1")
        self.assertEqual(result["change"]["candidate"]["SyncToken"],"0")
        self.assertTrue(result["change"]["candidate"]["sparse"])
        self.assertFalse(result["dispatch_enabled"])
    def test_service(self):
        result=prepare(self.rows,self.counts,"ItemService","Mod","Service",source_id="4",income_id="3",sales_price="12")
        self.assertEqual(result["change"]["candidate"]["UnitPrice"],"12.00")
    def test_collision(self):
        with self.assertRaises(ValueError):prepare(self.rows,self.counts,"Customer","Add","Supplier")
    def test_desktop_service_mode(self):
        rows=[{"kind":"Item","subtype":"ItemService","list_id":"80000-1","edit_sequence":"123","name":"Service","active":True,"account_type":"","sales_mode":"SalesOrPurchase"},
              {"kind":"Account","subtype":"Account","list_id":"80000-2","edit_sequence":"124","name":"Income","active":True,"account_type":"Income"}]
        result=desktop(rows,{"Item":1,"Account":1},CompanyScope("cfg","company"),"ItemService","Mod","ref","Administrator","Service",source_id="80000-1",income_id="80000-2",sales_price="15")
        self.assertFalse(result["dispatch_enabled"])
        rows[0].pop("sales_mode")
        with self.assertRaises(ValueError):desktop(rows,{"Item":1,"Account":1},CompanyScope("cfg","company"),"ItemService","Mod","ref","Administrator","Service",source_id="80000-1",income_id="80000-2",sales_price="15")
