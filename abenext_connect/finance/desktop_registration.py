"""Persistent customer/company registration. Read-only, fail closed.

QWC files may be generated before activation, but credentials cannot open
sessions until a verified tenant-scoped central entitlement is available.
One shared site-wide reader window is retained. No financial writes.
"""
import hmac
import secrets
import time
import frappe
from frappe.utils import now_datetime
from abenext_connect import customer_api as customers, entitlements
from abenext_connect.customer_scope import key
from . import desktop_probe as probe, desktop_probe_protocol as protocol
from . import master_preview as preview, master_import as importer
from . import registration_policy as policy

DOCTYPE="Abenext Connect Desktop Registration"


def _scope(configuration):
    cfg=frappe.get_doc(probe.DOCTYPE,configuration)
    if cfg.provider!="Desktop":
        raise ValueError("Select a Desktop configuration")
    company=customers._active(customers._get(customers.COMPANY,key("company",cfg.name)))
    owner=customers._active(customers._get(customers.CUSTOMER,company.customer))
    if company.configuration!=cfg.name:
        raise ValueError("Company scope differs")
    return cfg,company,owner


def _name(configuration):
    return key("desktop-registration",configuration)


def _operator():
    return frappe.conf.get("abenext_connect_desktop_registration_verified") is True


def _entitled(row):
    # The approved contract must eventually bind to row.customer,
    # row.company_scope and exact mapping. A local request never grants it.
    return entitlements.scoped_available("connect.finance",row.customer,row.company_scope)


def _current(row):
    try:
        cfg,company,owner=_scope(row.configuration)
        return bool(row.customer==owner.name and row.company_scope==company.name and
                    row.configuration_revision==str(cfg.modified) and row.frequency==cfg.frequency and
                    row.name==_name(cfg.name) and row.credential_hash)
    except (ValueError,frappe.DoesNotExistError,frappe.PermissionError,frappe.ValidationError):
        return False


def _effective(row):
    return policy.permitted(row.requested,_operator(),_entitled(row),_current(row))


def available():
    # No anonymous DB enumeration or new endpoint availability before the
    # current deny-only adapter is replaced by the approved central contract.
    # Until the approved central contract exists, do not advertise or
    # open persistent registrations to anonymous callers.
    return False


def _view(row):
    current=_current(row)
    return {"configured":True,"configuration":row.configuration,"company_file":row.company_file,
            "username":row.connector_user,"frequency":row.frequency,"requested":bool(row.requested),
            "effective_enabled":_effective(row),"current":current,"last_snapshot":row.last_snapshot or "",
            "status":row.run_status if current else "Revoked or configuration changed",
            "posting_enabled":False}


def _qwc(row):
    origin=protocol.site_origin(frappe.conf.get("host_name"),frappe.local.site)
    owner,file_id=policy.ids(str(frappe.local.site),row.company_scope)
    interval=policy.interval(row.frequency)
    # QBWC needs write permission to create its own FileID metadata on first add.
    # Persistent SOAP sessions remain entitlement-gated and query-only.
    return protocol.qwc(origin,row.connector_user,owner,file_id,
        "Abenext Connect Desktop "+row.company_scope[:12],interval_minutes=interval or None,
        registration_write=True)


@frappe.whitelist(methods=["GET"])
def status(configuration):
    probe._admin()
    cfg,_,_=_scope(configuration)
    name=_name(cfg.name)
    if not frappe.db.exists(DOCTYPE,name):
        return {"configured":False,"frequency":cfg.frequency,"effective_enabled":False,
                "requested":False,"status":"Not registered"}
    return _view(frappe.get_doc(DOCTYPE,name))


@frappe.whitelist(methods=["POST"])
def register(configuration,company_file,requested,confirmation):
    probe._admin()
    if confirmation!="REGISTER_PERSISTENT_READ_ONLY" or type(requested) is not bool:
        frappe.throw("Confirm persistent read-only registration.",frappe.ValidationError)
    try:path=preview.canonical_file(company_file)
    except ValueError as exc:frappe.throw(str(exc),frappe.ValidationError)
    with probe._lock():
        cfg,company,owner=_scope(configuration)
        policy.interval(cfg.frequency)
        name=_name(cfg.name)
        existing=frappe.get_doc(DOCTYPE,name) if frappe.db.exists(DOCTYPE,name) else None
        if existing and (existing.company_file!=path or existing.customer!=owner.name or existing.company_scope!=company.name):
            frappe.throw("Use a new company configuration for a different company file or owner.",frappe.PermissionError)
        # Two registrations for the same file and company name would be
        # indistinguishable on the current SOAP protocol; refuse them.
        others=frappe.get_all(DOCTYPE,filters={"company_file":path,"name":["!=",name]},
                             fields=["configuration"],limit_page_length=100)
        if others:
            frappe.throw("Company file path already reserved by a registration.",frappe.PermissionError)
        username=existing.connector_user if existing else secrets.token_hex(16)
        password=secrets.token_hex(24)
        values={"configuration":cfg.name,"customer":owner.name,"company_scope":company.name,
            "configuration_revision":str(cfg.modified),"company_file":path,"connector_user":username,
            "credential_hash":probe._digest(password),"generation":secrets.token_hex(16),
            "frequency":cfg.frequency,"requested":int(requested),"last_start":"0",
            "run_status":"Registered; activation blocked" if requested else "Registered; paused",
            "changed_by":frappe.session.user,"changed_at":now_datetime()}
        if existing:
            if probe._active()==username:probe._clear_active()
            existing.update(values);existing.save(ignore_permissions=True);row=existing
        else:row=customers._insert(DOCTYPE,name,values)
        qwc=_qwc(row)
        frappe.db.commit()
        return {**_view(row),"qwc":qwc,"password":password}


@frappe.whitelist(methods=["POST"])
def download_qwc(configuration):
    probe._admin()
    cfg,_,_=_scope(configuration)
    row=frappe.get_doc(DOCTYPE,_name(cfg.name))
    if not _current(row):
        frappe.throw("Rotate registration credentials first.",frappe.ValidationError)
    return {"qwc":_qwc(row),"username":row.connector_user,"posting_enabled":False}


@frappe.whitelist(methods=["POST"])
def revoke(configuration):
    probe._admin()
    with probe._lock():
        cfg,_,_=_scope(configuration)
        row=frappe.get_doc(DOCTYPE,_name(cfg.name))
        if probe._active()==row.connector_user:probe._clear_active()
        frappe.db.set_value(DOCTYPE,row.name,{"requested":0,"credential_hash":"",
            "generation":secrets.token_hex(16),"run_status":"Revoked",
            "changed_by":frappe.session.user,"changed_at":now_datetime()})
        frappe.db.commit()
    return {"effective_enabled":False,"status":"Revoked"}


def _row(user):
    name=frappe.db.get_value(DOCTYPE,{"connector_user":user},"name")
    return frappe.get_doc(DOCTYPE,name) if name else None


def authenticate(user,password):
    """Invoked under site lock by existing SOAP handler."""
    if not _operator():return None
    row=_row(user)
    if not row:return None
    if not _effective(row) or not hmac.compare_digest(row.credential_hash or "",probe._digest(password)):
        return ["","nvu"]
    active=probe._active()
    if active:
        previous=probe._read(active)
        if active!=user or previous.get("ticket") or (previous.get("mode")=="bank_check" and not previous.get("bank_saved") and previous.get("status")!="Failed"):return ["","busy"]
        probe._clear_active()
    now=time.time()
    if not policy.due(row.last_start,row.frequency,now):return ["","none"]
    cfg,company,owner=_scope(row.configuration)
    kinds=preview.selected_kinds(cfg)
    if not kinds:return ["","nvu"]
    ticket=secrets.token_hex(32)
    state={"expires":now+probe.TTL,"password_hash":"","configuration":cfg.name,
        "configuration_modified":str(cfg.modified),"expected":cfg.company_hint,
        "expected_path":row.company_file,"kinds":kinds,"preview":[],"mode":"snapshot",
        "persistent_registration":row.name,"registration_generation":row.generation,
        "scheduled":True,"run_id":secrets.token_hex(16),
        "import_state":importer.new_state(["Item" if k=="ItemService" else k for k in kinds]),
        "company_verified":False,"status":"Authenticated","ticket":ticket,"ref":"","error":""}
    frappe.db.set_value(DOCTYPE,row.name,{"last_start":str(int(now)),"run_status":"Reading"})
    frappe.db.commit()
    probe._write(user,state)
    probe._cache().set_value(probe.ACTIVE,user,expires_in_sec=probe.TTL)
    probe._cache().set_value(probe._key("ticket",ticket),user,expires_in_sec=probe.TTL)
    return [ticket,""]


def session_valid(state,user):
    row=_row(user)
    return bool(row and _effective(row) and state.get("persistent_registration")==row.name
        and state.get("registration_generation")==row.generation and state["configuration"]==row.configuration
        and state["configuration_modified"]==row.configuration_revision and state["expected_path"]==row.company_file)


def complete(user,state):
    if not session_valid(state,user):raise ValueError("Persistent registration revoked or changed")
    from .snapshot_api import persist_completed
    result=persist_completed(state,state["run_id"])
    frappe.db.set_value(DOCTYPE,state["persistent_registration"],{"last_snapshot":result["name"],"run_status":"Snapshot saved"})
    frappe.db.commit()
    return result


def finish(user,state):
    if state.get("mode")!="bank_check" and session_valid(state,user) and state["status"]!="Snapshot complete":
        frappe.db.set_value(DOCTYPE,state["persistent_registration"],"run_status","Read failed or closed")
        frappe.db.commit()
