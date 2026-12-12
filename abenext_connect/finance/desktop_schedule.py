"""One revocable, database-backed scheduled READ test per site.

All mutations are serialized by the existing desktop_probe window lock.
A new session verifies the saved company file/name before every run.
The credential is random high-entropy, stored as a hash, and never returned
again. No writes, customer feature activation or entitlement bypass.
"""
import hmac
import secrets
import time
from uuid import NAMESPACE_URL, uuid5

import frappe

from . import desktop_probe as probe
from . import desktop_probe_protocol as protocol
from . import master_preview as preview
from . import master_import as importer
from . import desktop_licensing as licensing
from abenext_connect.licensing_v2 import guard
from .schedule_policy import AUTH_SECONDS, authorized, due, interval_for

DOCTYPE = "Abenext Connect QB Test Schedule"
REGISTRATION = "desktop-read-test"


def _row():
    return frappe.db.get_value(DOCTYPE, REGISTRATION, [
        "configuration", "config_revision", "connector_user", "credential_hash",
        "company_file", "expires_epoch", "last_start_epoch", "interval_minutes",
        "enabled", "last_snapshot", "run_status"], as_dict=True)


def _current(row):
    return (row and authorized(row.enabled, row.expires_epoch, time.time())
            and str(frappe.db.get_value(probe.DOCTYPE, row.configuration, "modified")) == row.config_revision
            and guard.allowed("connect.automation")
            and licensing.configuration_available(row.configuration,row.config_revision))


def available():
    return bool(_current(_row()))


def session_valid(state, user):
    row = _row()
    return bool(_current(row) and row.connector_user == user
                and row.configuration == state["configuration"]
                and row.config_revision == state["configuration_modified"]
                and (state.get("mode")!="bank_check" or row.company_file==state["expected_path"]))


@frappe.whitelist(methods=["POST"])
def enable(name, company_file, confirmation):
    probe._admin()
    if confirmation != "SCHEDULED_READ_ONLY_TEST":
        frappe.throw("Confirm scheduled read-only testing first.", frappe.ValidationError)
    doc = frappe.get_doc(probe.DOCTYPE, name)
    doc.check_permission("read")
    guard.require_write("connect.automation")
    licensing.require_configuration(doc.name,str(doc.modified))
    if doc.provider != "Desktop":
        frappe.throw("Choose QuickBooks Desktop.", frappe.ValidationError)
    try:
        interval = interval_for(doc.frequency)
        path = preview.canonical_file(company_file)
        origin = protocol.site_origin(frappe.conf.get("host_name"), frappe.local.site)
    except ValueError as exc:
        frappe.throw(str(exc), frappe.ValidationError)
    username, password = secrets.token_hex(16), secrets.token_hex(24)
    owner = uuid5(NAMESPACE_URL, "abenext-connect:desktop-scheduled-read")
    file_id = uuid5(owner, str(frappe.local.site) + ":" + doc.name)
    qwc = protocol.qwc(origin, username, owner, file_id,
                       "Abenext Connect scheduled read " + doc.name[:12],
                       interval_minutes=interval, registration_write=True)
    values = {"configuration": doc.name, "config_revision": str(doc.modified),
              "connector_user": username, "credential_hash": probe._digest(password),
              "company_file": path, "expires_epoch": str(int(time.time()) + AUTH_SECONDS),
              "last_start_epoch": "0", "interval_minutes": interval, "enabled": 1,
              "last_snapshot": None, "run_status": "Waiting for Web Connector"}
    with probe._lock():
        if probe._active() and (probe._read(probe._active()) or {}).get("persistent_registration"):
            frappe.throw("Persistent Desktop session is active.",frappe.ValidationError)
        if probe._active():
            probe._clear_active()
        if frappe.db.exists(DOCTYPE, REGISTRATION):
            frappe.db.set_value(DOCTYPE, REGISTRATION, values)
        else:
            frappe.get_doc({"doctype": DOCTYPE, "name": REGISTRATION, **values}).insert(
                ignore_permissions=True, set_name=REGISTRATION)
        frappe.db.commit()
    return {"username": username, "password": password, "qwc": qwc,
            "interval_minutes": interval, "expires_in": AUTH_SECONDS}


@frappe.whitelist(methods=["POST"])
def disable():
    probe._admin()
    with probe._lock():
        row = _row()
        if row:
            frappe.db.set_value(DOCTYPE, REGISTRATION, {
                "enabled": 0, "credential_hash": "", "run_status": "Disabled"})
            if probe._active() == row.connector_user:
                probe._clear_active()
            frappe.db.commit()
    return {"enabled": False}


@frappe.whitelist(methods=["GET"])
def status():
    probe._admin()
    row = _row()
    if not row:
        return {"enabled": False, "status": "Not configured"}
    active = bool(_current(row))
    return {"enabled": active, "configuration": row.configuration,
            "interval_minutes": row.interval_minutes, "status": row.run_status if active else "Disabled, expired or configuration changed",
            "last_snapshot": row.last_snapshot, "expires_epoch": row.expires_epoch}


def authenticate(user, password):
    """Called with existing site lock; returns None for non-scheduled users."""
    row = _row()
    if not row or row.connector_user != user:
        return None
    if not _current(row) or not hmac.compare_digest(row.credential_hash or "", probe._digest(password)):
        return ["", "nvu"]
    active = probe._active()
    if active:
        old = probe._read(active)
        if active != user or old.get("ticket") or (old.get("mode")=="bank_check" and not old.get("bank_saved") and old.get("status")!="Failed"):
            return ["", "busy"]
        probe._clear_active()
    now = time.time()
    if not due(row.last_start_epoch, row.interval_minutes, now):
        return ["", "none"]
    doc = frappe.get_doc(probe.DOCTYPE, row.configuration)
    if doc.provider != "Desktop" or str(doc.modified) != row.config_revision:
        return ["", "nvu"]
    kinds = preview.selected_kinds(doc)
    if not kinds:
        return ["", "nvu"]
    # The existing callback reader handles all XML; only authentication and
    # completion are extended, so there is one SOAP endpoint and read engine.
    ticket = secrets.token_hex(32)
    state = {"expires": min(now + probe.TTL, float(row.expires_epoch)),
             "password_hash": "", "configuration": doc.name,
             "configuration_modified": row.config_revision, "expected": doc.company_hint,
             "expected_path": row.company_file, "kinds": kinds, "preview": [],
             "mode": "snapshot", "scheduled": True, "run_id": secrets.token_hex(16),
             "import_state": importer.new_state(["Item" if k == "ItemService" else k for k in kinds]),
             "company_verified": False, "status": "Authenticated", "ticket": ticket,
             "ref": "", "error": ""}
    frappe.db.set_value(DOCTYPE, REGISTRATION, {"last_start_epoch": str(int(now)),
                                               "run_status": "Reading"})
    frappe.db.commit()
    probe._write(user, state)
    probe._cache().set_value(probe.ACTIVE, user, expires_in_sec=probe.TTL)
    probe._cache().set_value(probe._key("ticket", ticket), user, expires_in_sec=probe.TTL)
    return [ticket, ""]


def complete(user, state):
    """Called inside the callback lock, after a fully verified read."""
    if not session_valid(state, user):
        raise ValueError("Scheduled authorization expired or changed")
    from .snapshot_api import persist_completed
    result = persist_completed(state, state["run_id"])
    frappe.db.set_value(DOCTYPE, REGISTRATION, {
        "last_snapshot": result["name"], "run_status": "Snapshot saved"})
    frappe.db.commit()
    return result


def finish(user, state):
    if state.get("mode")!="bank_check" and session_valid(state, user) and state["status"] != "Snapshot complete":
        frappe.db.set_value(DOCTYPE, REGISTRATION, {"run_status": "Read failed or closed"})
        frappe.db.commit()
