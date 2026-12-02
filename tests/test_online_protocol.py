import unittest
from urllib.parse import urlencode
from abenext_connect.finance import online_protocol as q

class OnlineTests(unittest.TestCase):
    def test_realm_and_callback(self):
        state="a"*64
        raw=urlencode({"state":state,"realmId":"12345","code":"abc"}).encode()
        self.assertEqual(q.callback_params(raw,state,"12345"),"abc")
        with self.assertRaises(ValueError):q.callback_params(raw,state,"12346")
        with self.assertRaises(ValueError):q.callback_params(raw+b"&state=x",state,"12345")
        with self.assertRaises(ValueError):q.base("Production","123/other")
    def test_query(self):
        self.assertIn("Active IN (true,false)",q.query("Customer",1))
        with self.assertRaises(ValueError):q.query("Invoice",1)
    def test_page(self):
        data={"QueryResponse":{"startPosition":1,"Customer":[{"Id":"1","SyncToken":"0","DisplayName":"Client","Active":True}]}}
        rows=q.parse_page(data,"Customer",1)
        self.assertEqual(rows[0]["id"],"1")
        self.assertNotIn("list_id",rows[0])
        s={"kinds":["Customer"],"index":0,"start":1,"rows":[],"done":False}
        self.assertTrue(q.append_page(s,rows)["done"])
    def test_tokens(self):
        self.assertEqual(q.tokens({"access_token":"access","refresh_token":"refresh","token_type":"bearer","expires_in":3600}),("access","refresh",3600))
