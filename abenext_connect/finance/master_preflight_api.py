"""Current approved Desktop proposal preflight. Internal read-only SOAP steps."""
import json
import secrets
import frappe
from frappe.utils import now_datetime
from . import desktop_probe as probe, desktop_registration as reg, master_request_api as requests
from . import master_changes as m, master_preflight as p, qbxml
from abenext_connect.intelligence import approval_api as approvals, approval_policy as rules
from abenext_connect import customer_api as c
from abenext_connect.sync import store
from abenext_connect.sync.reconcile import Scope

DOCTYPE="Abenext Connect Master Preflight"


def selection(name,cfg,path):
    if not probe._valid(name,64):raise ValueError("Invalid master request")
    row=frappe.get_doc(requests.DOCTYPE,name)
    if (cfg.provider!="Desktop" or (row.provider or "Desktop")!="Desktop" or row.configuration!=cfg.name
            or row.configuration_revision!=str(cfg.modified) or row.status!="Approved - blocked"
            or row.decided_by!=row.reviewer or not rules.independent(row.decided_by,row.requested_by,row.reviewer)
            or not approvals._assigned(cfg.name,str(cfg.modified),row.reviewer)):
        raise ValueError("Current independent master approval required")
    current,company,owner,snap,rows,counts=requests._snapshot(cfg.name,row.snapshot)
    registration=frappe.get_doc(reg.DOCTYPE,reg._name(cfg.name))
    if registration.company_file!=path or not reg._current(registration):raise ValueError("Company file differs")
    data=json.loads(row.request_json)
    mapping=requests._scope_key(current,snap)
    if (row.customer!=owner.name or row.company_scope!=company.name or row.scope_key!=mapping
        or row.snapshot_digest!=snap.content_digest or rules.fingerprint(data,owner.name,company.name,str(cfg.modified),
        snap.name,snap.content_digest,mapping)!=row.request_digest):
        raise ValueError("Approved evidence changed")
    change=p.restore(data,m.CompanyScope(cfg.name,company.name),row.requested_by,row.reviewer)
    return {"request":row.name,"digest":row.request_digest,"customer":owner.name,"company":company.name,
        "mapping":mapping,"target":row.target_key,"generation":registration.generation},change


def _current(state):
    cfg=frappe.get_doc(probe.DOCTYPE,state["configuration"])
    if not state["company_verified"] or str(cfg.modified)!=state["configuration_modified"]:
        raise ValueError("Current verified company required")
    sel,change=selection(state["master_check"]["request"],cfg,state["expected_path"])
    if sel!=state["master_check"]:raise ValueError("Master approval or registration changed")
    return sel,change


def send(state,major):
    if not isinstance(major,str) or not major.isascii() or not major.isdecimal() or len(major)>2 or int(major)<13:
        raise ValueError("QBXML 13 required")
    _,change=_current(state)
    ref=secrets.token_hex(16)
    if state["status"]=="Ready for master check":
        xml=m.preflight_query(change,scope=change.scope,ref=ref)
        state.update(status="Reading master check",ref=ref)
        return xml
    if state["status"]=="Ready for income check" and change.income_account:
        xml=qbxml.query("Account",ref,list_id=change.income_account.list_id)
        state.update(status="Reading income check",ref=ref)
        return xml
    raise ValueError("Invalid preflight state")


def receive(state,params):
    sel,change=_current(state)
    if params["hresult"].strip().lower() not in ("","0","0x00000000"):raise ValueError("Provider read failed")
    xml=params["response"];ref=state["ref"]
    if state["status"]=="Reading master check":
        p.verify_primary(change,xml,ref)
        if change.income_account:
            state.update(status="Ready for income check",primary_xml=xml,primary_ref=ref)
            return 60
        result=p.candidate(change,xml,ref,secrets.token_hex(16))
    elif state["status"]=="Reading income check":
        result=p.candidate(change,state["primary_xml"],state["primary_ref"],secrets.token_hex(16),xml,ref)
    else:raise ValueError("Invalid preflight response")
    # One stable journal entry per approved request. Read-only preparation
    # never claims it or advances to Dispatched/Succeeded.
    scope=Scope(sel["customer"],"quickbooks_desktop",sel["mapping"],change.kind,sel["target"])
    operation=rules.fingerprint("desktop-master-export-v1",store.scope_key(scope),sel["digest"])
    journal=store.ensure(operation,scope)
    if journal.state!="Pending":raise ValueError("Prior operation requires reconciliation")
    name=rules.fingerprint("master-preflight",sel["request"],ref)
    if not frappe.db.exists(DOCTYPE,name):
        c._insert(DOCTYPE,name,{"master_request":sel["request"],"configuration":state["configuration"],
            "customer":sel["customer"],"company_scope":sel["company"],"request_digest":sel["digest"],
            "operation_key":operation,"candidate_digest":result["candidate_digest"],"checked_at":now_datetime(),
            "result_json":json.dumps(result)})
    frappe.db.commit()
    state.pop("primary_xml",None);state.pop("primary_ref",None)
    state.update(status="Master preflight complete",master_result={**result,"name":name,"operation_key":operation,"journal_state":"Pending"})
    return 100


@frappe.whitelist(methods=["POST"])
def start(master_request):
    probe._admin()
    row=c._get(requests.DOCTYPE,master_request)
    registration=frappe.get_doc(reg.DOCTYPE,reg._name(row.configuration))
    return probe.prepare(row.configuration,registration.company_file,probe.CONFIRMATION,"master_check",master_request)


@frappe.whitelist(methods=["GET"])
def history(master_request):
    probe._admin()
    row=c._get(requests.DOCTYPE,master_request)
    records=frappe.get_all(DOCTYPE,filters={"master_request":row.name,"customer":row.customer,
        "company_scope":row.company_scope},fields=["name","operation_key","checked_at","result_json"],
        order_by="creation desc",limit_page_length=20)
    return [{"name":r.name,"checked_at":str(r.checked_at),"operation_key":r.operation_key,
        "journal_state":frappe.db.get_value(store.DOCTYPE,r.operation_key,"state"),
        **json.loads(r.result_json)} for r in records]
