"""Local consent-based Engage handoff preparation, no call API or dial."""
import re
import frappe
from frappe.utils import now_datetime
from abenext_connect import customer_api as c,portal_admin
from abenext_connect.finance import desktop_probe as probe
from . import api

DOCTYPE="Abenext Connect Call Handoff"


@frappe.whitelist(methods=["POST"])
def prepare(company_scope,membership,phone,purpose,consent_reference,confirmation):
    probe._admin()
    if confirmation!="CONFIRM_APPROVED_RECIPIENT_CALL_CONSENT":frappe.throw("Confirm recipient consent.",frappe.ValidationError)
    if not isinstance(phone,str) or not re.fullmatch(r"\+[1-9][0-9]{7,14}",phone):frappe.throw("Use E.164 number.",frappe.ValidationError)
    for v in (purpose,consent_reference):
        if not isinstance(v,str) or not 3<=len(v.strip())<=240 or any(ord(x)<32 or ord(x)==127 for x in v):
            frappe.throw("Enter bounded purpose and consent reference.",frappe.ValidationError)
    with probe._lock():
        owner,company,cfg=api._scope(company_scope)
        member_owner,member_company,member=portal_admin._context(membership)
        if member_owner.name!=owner.name or member_company.name!=company.name:frappe.throw("Membership scope differs.",frappe.PermissionError)
        # Phone is an operator assertion, not verified ownership or permission to dial.
        name=c.rules.key("engage-handoff",company.name,member.name,phone,purpose.strip(),consent_reference.strip(),str(cfg.modified))
        if not frappe.db.exists(DOCTYPE,name):
            if frappe.db.count(DOCTYPE,{"company_scope":company.name})>=100:frappe.throw("Handoff limit reached.",frappe.ValidationError)
            c._insert(DOCTYPE,name,{"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
                "configuration_revision":str(cfg.modified),"membership":member.name,"recipient_user":member.member,
                "phone":phone,"purpose":purpose.strip(),"consent_reference":consent_reference.strip(),
                "status":"Prepared - blocked","prepared_by":frappe.session.user,"prepared_at":now_datetime()})
            frappe.db.commit()
        row=c._get(DOCTYPE,name)
        api._bound(row,company_scope)
        return {"name":name,"status":row.status,"dial_enabled":False,"engage_contract_available":False}


@frappe.whitelist(methods=["POST"])
def cancel(company_scope,handoff,confirmation):
    """Cancel a local pending handoff only; never terminate a carrier call."""
    probe._admin()
    if confirmation!="CANCEL_LOCAL_CALL_HANDOFF":
        frappe.throw("Confirm exact local call handoff cancellation.",frappe.ValidationError)
    with probe._lock():
        row=c._get(DOCTYPE,handoff)
        api._bound(row,company_scope)
        if row.status not in ("Prepared - blocked","Cancelled"):
            frappe.throw("Only an unsent local handoff can be cancelled.",frappe.ValidationError)
        if row.status!="Cancelled":
            frappe.db.set_value(DOCTYPE,row.name,"status","Cancelled")
            frappe.db.commit()
        return {"name":row.name,"status":"Cancelled","carrier_call_changed":False}


@frappe.whitelist(methods=["GET"])
def history(company_scope):
    probe._admin()
    owner,company,cfg=api._scope(company_scope)
    return frappe.get_all(DOCTYPE,filters={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
        "configuration_revision":str(cfg.modified)},fields=["name","recipient_user","phone","purpose","status","prepared_at"],
        limit_page_length=100,order_by="creation desc")


@frappe.whitelist(methods=["GET"])
def engage_status():
    """Inspect co-installed Engage without dialing or exposing call records."""
    probe._admin()
    if "abenext_engage" not in frappe.get_installed_apps():
        return {"installed":False,"live_enabled":False,"dispatch_available":False,"route":""}
    try:
        from abenext_engage.live_operator_api import call_state
        from abenext_engage.live_phone_api import load
        state=call_state()
        saved=load()
        # Site-level readiness only. Never expose phone lists, route secrets,
        # active call IDs, artifacts or another customer's call history.
        current=bool(saved and state.get("agent")==saved["agent"] and
                     state.get("revision")==saved["revision"])
        stopped=state.get("stop_requested") is True
        live=bool(current and not stopped and state.get("live_enabled") is True)
        settings=saved["settings"] if saved else {}
        return {"installed":True,"configuration_saved":bool(saved),
                "incoming_configured":settings.get("incoming") is True,
                "outgoing_configured":settings.get("outgoing") is True,
                "runtime_matches_configuration":current,"live_enabled":live,
                "dispatch_available":bool(live and state.get("dispatch_available") is True),
                "stop_requested":stopped,"route":"/engage",
                "customer_call_mapping":False,"dial_enabled":False}
    except Exception:
        return {"installed":True,"live_enabled":False,"dispatch_available":False,
                "route":"/engage","status_unavailable":True}
