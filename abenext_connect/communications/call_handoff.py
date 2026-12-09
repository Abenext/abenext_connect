"""Local consent-based Engage handoff preparation, no call API or dial."""
import datetime
import hashlib
import hmac
import re
from zoneinfo import ZoneInfo
import frappe
from frappe.utils import now_datetime, get_datetime, get_system_timezone
from abenext_connect import customer_api as c,portal_admin,entitlements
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


def _history_ready(owner,company):
    return (frappe.conf.get("abenext_connect_engage_history_verified") is True
            and "abenext_engage" in frappe.get_installed_apps()
            and entitlements.scoped_available("connect.voice",owner.name,company.name))


def _linked_context(company_scope,handoff):
    row=c._get(DOCTYPE,handoff)
    owner,company,cfg=api._bound(row,company_scope)
    member_owner,member_company,member=portal_admin._context(row.membership)
    if (member_owner.name!=owner.name or member_company.name!=company.name
            or member.member!=row.recipient_user):
        frappe.throw("Current recipient membership required.",frappe.PermissionError)
    if not _history_ready(owner,company):
        frappe.throw("Engage history authorization or verification unavailable.",frappe.PermissionError)
    return row


def _call_evidence(row,request):
    """Exact outgoing request only; no lookup by phone or site-wide history."""
    if not isinstance(request,str) or not re.fullmatch(r"out:[0-9a-f]{32}",request):
        raise ValueError("Enter an exact outgoing Engage request reference")
    from abenext_engage.live_call_ledger import Ledger,CALL_SID
    from abenext_engage.provider_credentials import private_dir
    ledger=Ledger(private_dir())
    if not ledger.path.is_file():
        raise ValueError("Engage ledger unavailable")
    with ledger.transaction() as db:
        record=db.execute("""SELECT a.direction,a.state,a.digest,a.sid,a.created,
            c.peer_hash,COALESCE(a.terminal,o.status) AS carrier_status,o.duration_seconds,
            b.summary_state
            FROM attempts a JOIN live_context c ON c.request=a.request
            LEFT JOIN live_carrier_observation o ON o.request=a.request
            LEFT JOIN live_artifacts b ON b.request=a.request AND b.expires>?
            WHERE a.request=?""",(datetime.datetime.now(datetime.timezone.utc).timestamp(),request)).fetchone()
        if (not record or record["direction"]!="outgoing"
                or record["state"]!="terminal" or not CALL_SID.fullmatch(record["sid"] or "")):
            raise ValueError("Completed bound outgoing call required")
        digest=hashlib.sha256((record["digest"]+row.phone).encode()).hexdigest()
        if not hmac.compare_digest(record["peer_hash"],digest):
            raise ValueError("Call recipient differs")
        created=datetime.datetime.fromisoformat(record["created"])
        prepared=get_datetime(row.prepared_at)
        if prepared.tzinfo is None:
            prepared=prepared.replace(tzinfo=ZoneInfo(get_system_timezone()))
        if created.tzinfo is None or created<prepared:
            raise ValueError("Call predates handoff")
        return ledger,{"request":request,"direction":"outgoing","created_at":record["created"],
                       "carrier_status":record["carrier_status"] or "Not confirmed",
                       "duration_seconds":record["duration_seconds"],
                       "summary_available":record["summary_state"]=="draft"}


@frappe.whitelist(methods=["POST"])
def link_call(company_scope,handoff,request,confirmation):
    """Explicit operator association, not a claim of automated customer identity."""
    probe._admin()
    if confirmation!="LINK_EXACT_COMPLETED_ENGAGE_CALL":
        frappe.throw("Confirm exact call and customer association.",frappe.ValidationError)
    with probe._lock():
        row=_linked_context(company_scope,handoff)
        if row.status not in ("Prepared - blocked","Linked call") or (row.get("engage_request") and row.engage_request!=request):
            frappe.throw("Handoff cannot be relinked.",frappe.ValidationError)
        try:
            _,proof=_call_evidence(row,request)
        except Exception:
            frappe.throw("Exact completed outgoing call, matching recipient and current handoff required.",frappe.ValidationError)
        prior=frappe.db.get_value(DOCTYPE,{"engage_request":request},"name")
        if prior and prior!=row.name:
            frappe.throw("Call reference already assigned.",frappe.ValidationError)
        _linked_context(company_scope,handoff)
        if not row.get("engage_request"):
            frappe.db.set_value(DOCTYPE,row.name,{"engage_request":request,"status":"Linked call",
                "linked_by":frappe.session.user,"linked_at":now_datetime()})
            frappe.db.commit()
        return proof


@frappe.whitelist(methods=["POST"])
def call_details(company_scope,handoff,include_summary=False,confirmation=None):
    probe._admin()
    if type(include_summary) is not bool or confirmation!="VIEW_LINKED_ENGAGE_CALL":
        frappe.throw("Confirm linked call review.",frappe.ValidationError)
    with probe._lock():
        row=_linked_context(company_scope,handoff)
        if row.status!="Linked call" or not row.get("engage_request"):
            frappe.throw("Link the exact call first.",frappe.ValidationError)
        try:
            ledger,proof=_call_evidence(row,row.engage_request)
            if include_summary and proof["summary_available"]:
                proof["summary"]=ledger.artifact(row.engage_request,"summary")
        except Exception:
            frappe.throw("Linked call evidence or retained summary unavailable.",frappe.ValidationError)
        _linked_context(company_scope,handoff)
        return proof


@frappe.whitelist(methods=["GET"])
def history(company_scope):
    probe._admin()
    owner,company,cfg=api._scope(company_scope)
    rows=frappe.get_all(DOCTYPE,filters={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
        "configuration_revision":str(cfg.modified)},fields=["name","recipient_user","phone","purpose","status","prepared_at"],
        limit_page_length=100,order_by="creation desc")
    ready=_history_ready(owner,company)
    return [{**row,"call_history_available":ready} for row in rows]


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
