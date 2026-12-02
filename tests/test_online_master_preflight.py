import unittest
from unittest.mock import patch
from abenext_connect.finance import online_master_preflight as p

class OnlineMasterPreflightTests(unittest.TestCase):
    def test_stale_and_inactive(self):
        row={"Id":"1","SyncToken":"1","Active":True,"DisplayName":"Client"}
        self.assertEqual(p.verify_identity(row,"Customer","1","1")["name"],"Client")
        with self.assertRaises(ValueError):p.verify_identity(row,"Customer","1","0")
        row["Active"]=False
        with self.assertRaises(ValueError):p.verify_identity(row,"Customer","1")
    def test_safe_query(self):
        self.assertIn("DisplayName = 'ABC'",p.name_query("Employee","ABC"))
        with self.assertRaises(ValueError):p.name_query("Customer","X' OR 'a")
    def test_shared_names_and_no_dispatch(self):
        change={"entity":"Customer","operation":"Add","name":"ABC","source":None,"candidate":{"DisplayName":"ABC"}}
        with patch.object(p,"check_name",return_value=[]) as check:
            result=p.check(change,"Sandbox","123","bearer")
            self.assertFalse(result["dispatch_enabled"])
            self.assertEqual(check.call_count,3)
        with patch.object(p,"check_name",side_effect=[[],[],["2"]]):
            with self.assertRaises(ValueError):p.check(change,"Sandbox","123","bearer")
