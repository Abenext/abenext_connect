"""Offline callback lifecycle with fake Frappe/Redis, not a runtime test."""
import importlib.util
import sys
import time
import types
import unittest
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET


class Cache:
    def __init__(self):
        self.values = {}

    def get_value(self, key):
        return deepcopy(self.values.get(key))

    def set_value(self, key, value, expires_in_sec=None):
        self.values[key] = deepcopy(value)

    def delete_value(self, key):
        self.values.pop(key, None)


def load_probe(cache):
    frappe = types.ModuleType("frappe")
    frappe.whitelist = lambda **kw: lambda fn: fn
    frappe.cache = lambda: cache
    frappe.local = types.SimpleNamespace(site="test.example")
    frappe.session = types.SimpleNamespace(user="Administrator")
    frappe.request = types.SimpleNamespace(method="POST")
    frappe.db = types.SimpleNamespace(get_value=lambda *args: "revision1")
    api = types.ModuleType("abenext_connect.api")
    api.foundation_access = lambda user: user == "Administrator"
    werkzeug = types.ModuleType("werkzeug")
    wrappers = types.ModuleType("werkzeug.wrappers")
    wrappers.Response = lambda *args, **kw: (args, kw)
    path = Path(__file__).resolve().parents[1] / "abenext_connect/finance/desktop_probe.py"
    spec = importlib.util.spec_from_file_location("abenext_connect.finance._probe_test", path)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"frappe": frappe, "abenext_connect.api": api,
                                  "werkzeug": werkzeug, "werkzeug.wrappers": wrappers}):
        spec.loader.exec_module(module)
    module._lock = nullcontext
    return module


class WindowTests(unittest.TestCase):
    user = "a" * 32
    password = "b" * 48

    def setUp(self):
        self.cache = Cache()
        self.p = load_probe(self.cache)
        self.grant_calls=[]
        # Test-only fake central grant facade. Never installed in the app.
        def authorize(state,ticket,xml):
            self.grant_calls.append(("authorize",state["ref"]))
            state["licence_query"]={"journal":"test-journal","ref":state["ref"]}
        def settle(state,outcome):
            if state.pop("licence_query",None):self.grant_calls.append(("settle",outcome))
        self.p.licensing=types.SimpleNamespace(
            configuration_available=lambda *args:True,
            authorize_query=authorize,
            pending_matches=lambda state:bool(state.get("licence_query") and state["licence_query"]["ref"]==state["ref"]),
            settle_pending=settle)
        self.state = {"expires": time.time() + 900,
                      "password_hash": self.p._digest(self.password),
                      "status": "Waiting for Web Connector", "ticket": "",
                      "configuration": "config1", "configuration_modified": "revision1",
                      "expected_path": r"c:\books\test.qbw", "expected": "Example",
                      "company_verified": False, "ref": "", "error": "",
                      "kinds": ["Customer"], "preview": []}
        self.p._write(self.user, self.state)
        self.cache.set_value(self.p.ACTIVE, self.user)

    def auth(self):
        return self.p._authenticate({"strUserName": self.user, "strPassword": self.password})

    def send(self, ticket, path=r"C:\Books\Test.QBW"):
        return self.p._callback("sendRequestXML", {
            "ticket": ticket, "strCompanyFileName": path, "qbXMLMajorVers": "13",
            "qbXMLMinorVers": "0"})

    def receive(self, ticket, xml):
        return self.p._callback("receiveResponseXML", {
            "ticket": ticket, "response": xml, "hresult": "0"})

    def test_full_read_only_preview(self):
        ticket, company = self.auth()
        self.assertTrue(ticket)
        self.assertEqual(company, "")
        self.assertEqual(self.auth(), ["", "nvu"])
        req = ET.fromstring(self.send(ticket))[0][0]
        self.assertEqual(req.tag, "CompanyQueryRq")
        ref = req.attrib["requestID"]
        xml = f'<QBXML><QBXMLMsgsRs><CompanyQueryRs requestID="{ref}" statusCode="0"><CompanyRet><CompanyName>Example</CompanyName></CompanyRet></CompanyQueryRs></QBXMLMsgsRs></QBXML>'
        self.assertEqual(self.receive(ticket, xml), 10)
        req = ET.fromstring(self.send(ticket))[0][0]
        self.assertEqual(req.tag, "CustomerQueryRq")
        ref = req.attrib["requestID"]
        xml = f'<QBXML><QBXMLMsgsRs><CustomerQueryRs requestID="{ref}" statusCode="0"><CustomerRet><ListID>80000-1</ListID><Name>Example Customer</Name></CustomerRet></CustomerQueryRs></QBXMLMsgsRs></QBXML>'
        self.assertEqual(self.receive(ticket, xml), 100)
        state = self.p._read(self.user)
        self.assertEqual(state["status"], "Preview complete")
        self.assertEqual(state["preview"][0]["names"], ["Example Customer"])
        self.assertEqual([x[0] for x in self.grant_calls],["authorize","settle","authorize","settle"])
        self.assertEqual([x[1] for x in self.grant_calls if x[0]=="settle"],["used","used"])
        self.p._callback("closeConnection", {"ticket": ticket})
        self.assertEqual(self.p._read(self.user)["ticket"], "")
        self.assertEqual(self.send(ticket), "")

    def test_wrong_company_path(self):
        ticket, _ = self.auth()
        self.assertEqual(self.send(ticket, r"C:\Books\Other.QBW"), "")
        self.assertEqual(self.p._read(self.user)["status"], "Failed")

    def test_stop_revokes_active_ticket(self):
        ticket, _ = self.auth()
        self.p.stop()
        self.assertEqual(self.send(ticket), "")
        self.assertIsNone(self.p._read(self.user))
        with patch.dict(sys.modules, {"abenext_connect.finance.desktop_registration": types.SimpleNamespace(available=lambda: False, authenticate=lambda *args: None), "abenext_connect.finance.desktop_schedule": types.SimpleNamespace(authenticate=lambda *args: None)}):
            self.assertEqual(self.auth(), ["", "nvu"])

    def test_expiry_and_closed_default(self):
        self.state["expires"] = time.time() - 1
        self.cache.set_value(self.p._key("user", self.user), self.state)
        scheduled = types.SimpleNamespace(available=lambda: False, authenticate=lambda *args: None)
        with patch.dict(sys.modules, {"abenext_connect.finance.desktop_registration": types.SimpleNamespace(available=lambda: False, authenticate=lambda *args: None), "abenext_connect.finance.desktop_schedule": scheduled}):
            self.assertEqual(self.auth(), ["", "nvu"])
        self.assertIsNone(self.p._active())
        scheduled = types.SimpleNamespace(available=lambda: False, authenticate=lambda *args: None)
        with patch.dict(sys.modules, {"abenext_connect.finance.desktop_registration": types.SimpleNamespace(available=lambda: False, authenticate=lambda *args: None), "abenext_connect.finance.desktop_schedule": scheduled}):
            self.assertEqual(self.p.soap()[1]["status"], 403)

    def test_certificate_preflight_never_opens_session(self):
        self.p.stop()
        for method in ("GET", "HEAD"):
            with self.subTest(method=method):
                self.p.frappe.request.method = method
                with patch.object(self.p, "_active", side_effect=AssertionError("preflight must not read session")), \
                     patch.object(self.p, "_authenticate", side_effect=AssertionError("preflight must not authenticate")), \
                     patch.object(self.p.protocol, "parse_soap", side_effect=AssertionError("preflight must not parse SOAP")):
                    body, response = self.p.soap()
                self.assertEqual(response["status"], 200)
                self.assertEqual(response["headers"]["Cache-Control"], "no-store")
                self.assertEqual(body, ("QuickBooks Web Connector endpoint" if method == "GET" else "",))
                self.assertIsNone(self.p._active())

    def test_snapshot_progress_is_aggregate_and_scoped(self):
        capture = self.p.importer.new_state(["Customer", "Account"])
        capture.update(index=1, pages=1, rows=[{"kind": "Customer", "name": "Private name"}])
        self.state.update(mode="snapshot", import_state=capture,
                          company_verified=True, status="Reading snapshot")
        self.p._write(self.user, self.state)
        doc = types.SimpleNamespace(name="config1", modified="revision1",
                                    check_permission=lambda permission: None)
        with patch.object(self.p.frappe, "get_doc", return_value=doc, create=True):
            result = self.p.status("config1", self.user)
            self.assertEqual(result["progress"], {"counts": {"Customer": 1, "Account": 0},
                "total": 1, "completed_types": 1, "types": 2, "current_type": "Account", "pages": 1})
            self.assertTrue(result["company_verified"])
            self.assertFalse(result["connection_verified"])
            self.assertIsNone(result["snapshot"])
            self.assertNotIn("Private name", str(result))
            doc.modified = "changed"
            self.assertEqual(self.p.status("config1", self.user)["status"], "Expired or unavailable")

    def test_old_window_replaced(self):
        self.cache.set_value(self.p.ACTIVE, "c" * 32)
        with patch.dict(sys.modules, {"abenext_connect.finance.desktop_registration": types.SimpleNamespace(available=lambda: False, authenticate=lambda *args: None), "abenext_connect.finance.desktop_schedule": types.SimpleNamespace(authenticate=lambda *args: None)}):
            self.assertEqual(self.auth(), ["", "nvu"])


    def test_bank_file_binding_rejects_other_company(self):
        ticket,_=self.auth()
        self.state=self.p._read(self.user)
        self.state.update(mode="bank_check",expected_path="")
        self.p._write(self.user,self.state)
        def validate(state):
            if state["expected_path"]!=r"c:\books\test.qbw":
                raise ValueError("Mismatch")
        checks=types.SimpleNamespace(validate_desktop_session=validate)
        with patch.dict(sys.modules,{"abenext_connect.finance.statement_check_api":checks}):
            self.assertEqual(self.send(ticket,r"C:\Books\Other.QBW"),"")
        self.assertEqual(self.p._read(self.user)["status"],"Failed")

    def test_bank_file_binding_accepts_only_verified_path(self):
        ticket,_=self.auth()
        self.state=self.p._read(self.user)
        self.state.update(mode="bank_check",expected_path="")
        self.p._write(self.user,self.state)
        seen=[]
        def validate(state):
            seen.append(state["expected_path"])
            if state["expected_path"]!=r"c:\books\test.qbw":
                raise ValueError("Mismatch")
        checks=types.SimpleNamespace(validate_desktop_session=validate)
        with patch.dict(sys.modules,{"abenext_connect.finance.statement_check_api":checks}):
            req=ET.fromstring(self.send(ticket))[0][0]
        self.assertEqual(req.tag,"CompanyQueryRq")
        self.assertEqual(seen,[r"c:\books\test.qbw"])
        self.assertEqual(self.p._read(self.user)["expected_path"],r"c:\books\test.qbw")


    def test_reserved_reader_reuses_credentials_once(self):
        from abenext_connect import finance
        self.state.update(mode="bank_check",bank_reuse=True,scheduled=True,password_hash="")
        self.p._write(self.user,self.state)
        row=types.SimpleNamespace(credential_hash=self.p._digest(self.password))
        schedule=types.SimpleNamespace(_row=lambda:row,session_valid=lambda state,user:True)
        registration=types.SimpleNamespace()
        checks=types.SimpleNamespace(validate_desktop_session=lambda state:None)
        with patch.dict(sys.modules,{"abenext_connect.finance.desktop_schedule":schedule,
                "abenext_connect.finance.desktop_registration":registration,
                "abenext_connect.finance.statement_check_api":checks}), patch.object(finance,"desktop_schedule",schedule,create=True), patch.object(finance,"desktop_registration",registration,create=True), patch.object(finance,"statement_check_api",checks,create=True):
            self.assertEqual(self.p._authenticate({"strUserName":self.user,"strPassword":"c"*48}),["","nvu"])
            ticket,company=self.auth()
            self.assertTrue(ticket)
            self.assertEqual(company,"")
            self.assertEqual(self.auth(),["","nvu"])
            self.assertEqual(self.p._read(self.user)["status"],"Authenticated")

    def test_central_denial_and_duplicate_dispatch(self):
        self.p.licensing.configuration_available=lambda *args:False
        self.assertEqual(self.auth(),["","nvu"])
        self.p.licensing.configuration_available=lambda *args:True
        ticket,_=self.auth()
        self.assertTrue(self.send(ticket))
        self.assertEqual(self.send(ticket),"")
        self.assertEqual([x[0] for x in self.grant_calls],["authorize","settle"])
        self.assertEqual(self.grant_calls[-1],("settle","unknown"))
