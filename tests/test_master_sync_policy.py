import unittest
from abenext_connect.finance.master_sync_policy import compare,accept_remote,remote

class MasterSyncTests(unittest.TestCase):
    def check(self,local,other,direction="Two-way"):
        return compare("local",local,1,"Original","0","1",other,direction)
    def test_changes(self):
        observed={"id":"1","name":"Remote","version":"1","active":True}
        self.assertEqual(self.check("Original",observed)["action"],"Import")
        self.assertEqual(accept_remote(self.check("Original",observed)),("Remote","1"))
        result=self.check("Local",observed)
        self.assertEqual(result["action"],"Review conflict")
        with self.assertRaises(ValueError):accept_remote(result)
        self.assertEqual(accept_remote(result,True),("Remote","1"))
        self.assertEqual(self.check("Original",observed,"Export only")["action"],"Direction disabled")
    def test_missing_and_version(self):
        self.assertEqual(self.check("Original",None)["action"],"Review missing record")
        observed={"id":"1","name":"Original","version":"1","active":True}
        self.assertEqual(self.check("Local",observed)["action"],"Export")
        self.assertTrue(self.check("Original",observed)["provider_version_changed"])
        self.assertFalse(self.check("Local",observed)["dispatch_enabled"])
    def test_provider_ids(self):
        rows=[{"kind":"Customer","id":"1","name":"ABC","sync_token":"0","active":True}]
        self.assertEqual(remote(rows,"Online","Customer","1")["version"],"0")
        self.assertIsNone(remote(rows,"Online","Vendor","1"))
