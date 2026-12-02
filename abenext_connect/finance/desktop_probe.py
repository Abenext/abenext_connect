"""Private-development, expiring read-only QBWC diagnostic.

No commercial entitlement bypass: this endpoint only verifies a company name,
does not enable features, sync records, persist master records in the database or accept QBXML
from administrators. Must be deployed only to an isolated test site.
"""
import hashlib
import hmac
import re
import secrets
import time
from uuid import NAMESPACE_URL, uuid5

import frappe
from frappe.utils import get_url
from werkzeug.wrappers import Response

from abenext_connect.api import foundation_access
from . import desktop_probe_protocol as protocol
from . import master_preview as preview

TTL = 900
DOCTYPE = "Abenext Connect QB Configuration"
PREFIX = "abenext_connect:desktop_probe:"


def _admin():
    if not foundation_access(frappe.session.user):
        frappe.throw("Administrator access required.", frappe.PermissionError)


def _cache():
    return frappe.cache()


def _key(kind, token):
    return PREFIX + kind + ":" + token


def _valid(value, size):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{" + str(size) + "}", value) is not None


def _read(user):
    if not _valid(user, 32):
        return None
    state = _cache().get_value(_key("user", user))
    return state if state and state["expires"] > time.time() else None


def _write(user, state):
    remaining = max(1, int(state["expires"] - time.time()))
    _cache().set_value(_key("user", user), state, expires_in_sec=remaining)


def _lock(user):
    # Redis raw lock names must be explicitly site scoped.
    scope = hashlib.sha256(str(frappe.local.site).encode()).hexdigest()
    return _cache().lock(PREFIX + scope + ":" + user, timeout=15, blocking_timeout=3)


def _digest(secret):
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def _test_site():
    # Frappe developer mode is an infrastructure boundary, not a licensing grant.
    # Never expose this diagnostic on customer production installations.
    return bool(frappe.conf.get("developer_mode"))


@frappe.whitelist(methods=["POST"])
def prepare(name, company_file=None):
    _admin()
    if not _test_site():
        frappe.throw("Diagnostic requires an isolated developer-mode site.", frappe.PermissionError)
    doc = frappe.get_doc(DOCTYPE, name)
    doc.check_permission("read")
    if doc.provider != "Desktop":
        frappe.throw("Choose QuickBooks Desktop first.", frappe.ValidationError)
    try:
        expected_path = preview.canonical_file(company_file)
    except ValueError as exc:
        frappe.throw(str(exc), frappe.ValidationError)
    kinds = preview.selected_kinds(doc)
    if not kinds:
        frappe.throw("Select at least one master type.", frappe.ValidationError)
    username, password = secrets.token_hex(16), secrets.token_hex(24)
    site_url = get_url().rstrip("/")
    owner = uuid5(NAMESPACE_URL, "abenext-connect:desktop-diagnostic")
    file_id = uuid5(owner, str(frappe.local.site) + ":" + doc.name)
    qwc = protocol.qwc(site_url, username, owner, file_id,
                       "Abenext Connect diagnostic " + doc.name[:12])
    state = {"expires": time.time() + TTL, "password_hash": _digest(password),
             "configuration": doc.name, "expected": doc.company_hint,
             "expected_path": expected_path, "kinds": kinds, "preview": [],
             "configuration_modified": str(doc.modified), "company_verified": False,
             "status": "Waiting for Web Connector", "ticket": "", "ref": "",
             "error": ""}
    _write(username, state)
    return {"username": username, "password": password, "qwc": qwc,
            "expires_in": TTL}


@frappe.whitelist(methods=["GET"])
def status(name, username):
    _admin()
    if not _test_site():
        frappe.throw("Diagnostic unavailable.", frappe.PermissionError)
    doc = frappe.get_doc(DOCTYPE, name)
    doc.check_permission("read")
    state = _read(username)
    if not state or state["configuration"] != doc.name or state.get("configuration_modified") != str(doc.modified):
        return {"status": "Expired or unavailable", "connection_verified": False}
    return {"status": state["status"],
            "connection_verified": state["status"] == "Preview complete",
            "error": state["error"],
            "preview": state.get("preview", []) if state["status"] == "Preview complete" else []}


def _authenticate(params):
    user, password = params["strUserName"], params["strPassword"]
    if not _valid(user, 32) or not _valid(password, 48):
        return ["", "nvu"]
    with _lock(user):
        state = _read(user)
        if not state or state["status"] != "Waiting for Web Connector" or not hmac.compare_digest(state["password_hash"], _digest(password)):
            return ["", "nvu"]
        ticket = secrets.token_hex(32)
        state.update(status="Authenticated", ticket=ticket, password_hash="")
        _write(user, state)
        _cache().set_value(_key("ticket", ticket), user, expires_in_sec=TTL)
        # Empty company path instructs QBWC to use the open company.
        # Only fixed CompanyQuery and bounded master read queries are sent.
        return [ticket, ""]


def _callback(operation, params):
    ticket = params.get("ticket", "")
    if not _valid(ticket, 64):
        return _invalid(operation)
    user = _cache().get_value(_key("ticket", ticket))
    if not _valid(user, 32):
        return _invalid(operation)
    with _lock(user):
        state = _read(user)
        if not state or not hmac.compare_digest(state["ticket"], ticket):
            return _invalid(operation)
        if operation == "getLastError":
            return state["error"] or "No diagnostic error."
        if operation == "closeConnection":
            if state["status"] not in ("Preview complete", "Failed"):
                state.update(status="Failed", error="Session closed before company verification.")
            _write(user, state)
            _cache().delete_value(_key("ticket", ticket))
            return "Diagnostic closed"
        if operation == "connectionError":
            state.update(status="Failed", error="QuickBooks could not open the connection.")
            _write(user, state)
            return "done"
        if operation == "sendRequestXML":
            # Verify the reported Windows path before every query.
            try:
                correct_path = preview.canonical_file(params["strCompanyFileName"]) == state["expected_path"]
                current_modified = frappe.db.get_value(DOCTYPE, state["configuration"], "modified")
                correct_path = correct_path and str(current_modified) == state["configuration_modified"]
            except (ValueError, KeyError):
                correct_path = False
            if not correct_path:
                state.update(status="Failed", error="Company file or configuration changed.")
                _write(user, state)
                return ""
        if operation == "sendRequestXML" and state["status"] == "Authenticated":
            ref = secrets.token_hex(16)
            try:
                xml = protocol.company_query(ref, params["qbXMLMajorVers"], params["qbXMLMinorVers"])
            except ValueError:
                state.update(status="Failed", error="Unsupported QuickBooks XML version.")
                _write(user, state)
                return ""
            state.update(status="Checking company", ref=ref)
            _write(user, state)
            return xml
        if operation == "receiveResponseXML" and state["status"] == "Checking company":
            try:
                matched = params["hresult"].strip().lower() in ("", "0", "0x00000000") and protocol.company_matches(
                    params["response"], state["ref"], state["expected"])
            except (ValueError, UnicodeError):
                matched = False
            state.update(status="Ready for preview" if matched else "Failed",
                         company_verified=matched,
                         error="" if matched else "Company name mismatch or unsuccessful CompanyQuery.")
            _write(user, state)
            return 10 if matched else -1
        if operation == "sendRequestXML" and state["status"] == "Ready for preview":
            if not state["company_verified"] or not params["qbXMLMajorVers"].isdigit() or int(params["qbXMLMajorVers"]) < 13:
                state.update(status="Failed", error="Preview requires verified company and QBXML 13 or later.")
                _write(user, state)
                return ""
            ref = secrets.token_hex(16)
            kind = state["kinds"][len(state["preview"])]
            xml = preview.start(kind, ref)
            state.update(status="Reading master preview", ref=ref, current_kind=kind)
            _write(user, state)
            return xml
        if operation == "receiveResponseXML" and state["status"] == "Reading master preview":
            try:
                if params["hresult"].strip().lower() not in ("", "0", "0x00000000"):
                    raise ValueError("Provider error")
                row = preview.summarize(params["response"], state["current_kind"], state["ref"])
                state["preview"].append(row)
            except (ValueError, UnicodeError):
                state.update(status="Failed", error="Master preview failed; no records were imported.")
                _write(user, state)
                return -1
            done = len(state["preview"]) == len(state["kinds"])
            state["status"] = "Preview complete" if done else "Ready for preview"
            _write(user, state)
            return 100 if done else 10 + 80 * len(state["preview"]) // len(state["kinds"])
        return _invalid(operation)


def _invalid(operation):
    return {"receiveResponseXML": -1, "connectionError": "done",
            "getLastError": "Expired or invalid diagnostic session.",
            "closeConnection": "Diagnostic closed"}.get(operation, "")


@frappe.whitelist(allow_guest=True, methods=["POST"])
def soap():
    if not _test_site():
        return Response("Diagnostic unavailable", status=403, mimetype="text/plain")
    try:
        if not frappe.request.content_length or frappe.request.content_length > protocol.MAX_XML:
            raise ValueError("Invalid request size")
        ns, operation, params = protocol.parse_soap(frappe.request.get_data(cache=True))
        if operation in ("serverVersion", "clientVersion"):
            value = "1.0" if operation == "serverVersion" else ""
        elif operation == "authenticate":
            value = _authenticate(params)
        else:
            value = _callback(operation, params)
        return Response(protocol.soap_response(ns, operation, value),
                        content_type=("application/soap+xml" if ns == protocol.SOAP12 else "text/xml") + "; charset=utf-8")
    except (ValueError, UnicodeError):
        return Response("Invalid diagnostic request", status=400, mimetype="text/plain")
    except Exception:
        # Do not log raw SOAP bodies, credentials or company contents.
        return Response("Diagnostic unavailable", status=503, mimetype="text/plain")
