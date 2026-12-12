"""Read-only smoke checks for a fresh, isolated Connect staging site.

No activation, HTTP calls, provider access, credentials, DB writes or licence
overrides. Run using Bench execute after installation. A pass is not release
approval, and does not establish infrastructure isolation.
"""
import re
import uuid

INSTALLATION="Abenext Connect Licence Installation"
OPERATION="Abenext Connect Licence Operation"
REQUIRED_FIELDS={
    INSTALLATION:("installation_id","site_domain","licence_id","signing_secret",
                  "keys_json","entitlement_json","last_seen_issued_at","revocation_epoch"),
    OPERATION:("licence_id","installation_id","operation_id","operation_json","customer",
               "company_scope","state","grant_id","reservation_id","grant_json",
               "expires_epoch","started_epoch","outcome","units_used"),
}
EVENT="abenext_connect.licensing_v2.guard.document_event"
SCHEDULER=("abenext_connect.licensing_v2.service.refresh_due",
           "abenext_connect.licensing_v2.usage.reconcile_tick")


def _flatten(value):
    if isinstance(value,str):return {value}
    if isinstance(value,(list,tuple)):
        return set().union(*(_flatten(v) for v in value))
    if isinstance(value,dict):
        return set().union(*(_flatten(v) for v in value.values()))
    return set()


def report():
    import frappe
    from . import guard, service
    from .operation_policy import FEATURES

    if not re.fullmatch(r"connect-test-[a-z0-9-]+\.local",frappe.local.site):
        raise PermissionError("Disposable Connect staging site required")
    checks={}
    for doctype,fields in REQUIRED_FIELDS.items():
        exists=bool(frappe.db.exists("DocType",doctype))
        checks[doctype+":metadata"]=exists
        checks[doctype+":columns"]=exists and all(frappe.db.has_column(doctype,field) for field in fields)
        checks[doctype+":private"]=exists and not frappe.get_meta(doctype).permissions
    checks["secret_password_field"]=checks[INSTALLATION+":metadata"] and frappe.get_meta(INSTALLATION).get_field("signing_secret").fieldtype=="Password"
    checks["before_request_hook"]="abenext_connect.licensing_v2.guard.before_request" in _flatten(frappe.get_hooks("before_request"))
    hooks=frappe.get_hooks("doc_events").get("*",{})
    for event in ("validate","on_submit","on_cancel","on_trash"):
        checks["document_hook:"+event]=EVENT in _flatten(hooks.get(event,[]))
    scheduler=frappe.get_hooks("scheduler_events")
    checks["settlement_refresh_hooks"]=set(SCHEDULER).issubset(_flatten(scheduler))
    row=service.row()
    try:checks["installation_uuid"]=bool(row and str(uuid.UUID(row.installation_id,version=4))==row.installation_id)
    except (ValueError,TypeError,AttributeError):checks["installation_uuid"]=False
    checks["fresh_unactivated"]=bool(row and not row.licence_id and not row.entitlement_json and not row.keys_json)
    state,_=service.state()
    checks["read_only_default"]=state.state=="read_only" and state.reason=="no_entitlement"
    checks["all_features_denied"]=all(not guard.allowed(feature) for feature in FEATURES)
    checks["no_operations"]=checks[OPERATION+":metadata"] and frappe.db.count(OPERATION)==0
    checks["local_read_allowed"]=guard.decision("abenext_connect.finance.snapshot_api.snapshot_rows","GET",state.state,())
    checks["posting_denied"]=not guard.decision("abenext_connect.finance.online_export_api.dispatch_production","POST",state.state,())
    checks["internal_resource_denied"]=guard.generic_document_denied("/api/resource/Abenext%20Connect%20Licence%20Installation/installation","GET","",{})
    checks["unrelated_erp_allowed"]=not guard.generic_document_denied("/api/resource/Sales%20Invoice/test","PUT","",{})
    return {"checks":checks,"passed":all(checks.values()),"production_ready":False,
            "activation_attempted":False,"external_operations_attempted":False}
