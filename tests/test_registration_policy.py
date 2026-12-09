import unittest
from abenext_connect.finance import registration_policy as p
from abenext_connect.finance.desktop_probe_protocol import qwc,safe_xml

class RegistrationTests(unittest.TestCase):
    def test_stable_qwc_identity(self):
        owner,file=p.ids("example.test","company-1")
        self.assertEqual((owner,file),p.ids("example.test","company-1"))
        self.assertNotEqual(file,p.ids("example.test","company-2")[1])
        root=safe_xml(qwc("https://example.test","a"*32,owner,file,"Connect",interval_minutes=p.interval("Hourly")))
        self.assertEqual(root.findtext("IsReadOnly"),"true")
        self.assertEqual(root.findtext("Scheduler/RunEveryNMinutes"),"60")
        self.assertNotIn("Password",[child.tag for child in root])
    def test_due(self):
        self.assertTrue(p.due(0,"Manual",60))
        self.assertFalse(p.due(20,"Manual",60))
        self.assertFalse(p.due(100,"Hourly",3599))
        with self.assertRaises(ValueError):p.interval("Daily")
    def test_activation(self):
        self.assertFalse(p.permitted(True,True,False,True))
        self.assertFalse(p.permitted(True,False,True,True))
        self.assertFalse(p.permitted(True,True,True,False))

    def test_persistent_qwc_requests_metadata_registration_permission(self):
        # Exercise the actual persistent QWC builder without importing Frappe.
        import ast
        from pathlib import Path
        from types import SimpleNamespace
        source=(Path(__file__).resolve().parents[1]/"abenext_connect/finance/desktop_registration.py").read_text()
        node=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=="_qwc")
        from abenext_connect.finance import desktop_probe_protocol as protocol
        ns={"frappe":SimpleNamespace(conf={"host_name":"https://example.test"},local=SimpleNamespace(site="example.test")),
            "protocol":protocol,"policy":p}
        exec(compile(ast.Module(body=[node],type_ignores=[]),"<persistent-qwc>","exec"),ns)
        row=SimpleNamespace(company_scope="company-1",connector_user="a"*32,frequency="15 minutes")
        root=safe_xml(ns["_qwc"](row))
        owner,file=p.ids("example.test","company-1")
        self.assertEqual(root.findtext("IsReadOnly"),"false")
        self.assertEqual(root.findtext("OwnerID"),"{"+str(owner).upper()+"}")
        self.assertEqual(root.findtext("FileID"),"{"+str(file).upper()+"}")
        self.assertEqual(root.findtext("UserName"),row.connector_user)
        self.assertEqual(root.findtext("Scheduler/RunEveryNMinutes"),"15")
        self.assertIsNone(root.find("Password"))
        with self.assertRaises(ValueError):
            protocol.require_query_only("<QBXML><QBXMLMsgsRq><InvoiceAddRq/></QBXMLMsgsRq></QBXML>")
