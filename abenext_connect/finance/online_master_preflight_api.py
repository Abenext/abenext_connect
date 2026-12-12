"""Read-only approved Online master preflight and durable journal reservation.

Network work is centrally granted; current frozen
approval, realm, generation and owner are checked again before persistence.
No arbitrary provider endpoint, no provider write.
"""
import json
import frappe
from frappe.utils import now_datetime
from . import master_request_api as requests, online_api as online, online_master_preflight as policy
from . import desktop_probe as probe
from .master_preflight_api import DOCTYPE
from abenext_connect import customer_api as c
from abenext_connect.intelligence import approval_api as approvals, approval_policy as rules, draft_api as drafts
from abenext_connect.sync import store
from abenext_connect.sync.reconcile import Scope


def _selection(master_request):
    row=c._get(requests.DOCTYPE,master_request)
    cfg,company,owner=online._context(row.configuration)
    conn=online._doc(cfg,company,owner)
    if (row.provider!="Online" or row.status!="Approved - blocked" or row.decided_by!=row.reviewer
        or not rules.independent(row.decided_by,row.requested_by,row.reviewer)
        or not approvals._assigned(cfg.name,str(cfg.modified),row.reviewer)
        or row.configuration_revision!=str(cfg.modified) or not conn.authorized):
        raise ValueError("Current independent Online master approval required")
    _,_,_,snap,records,counts=requests._snapshot(cfg.name,row.online_snapshot)
    mapping=requests._scope_key(cfg,snap)
    result=json.loads(row.request_json)
    if (row.customer!=owner.name or row.company_scope!=company.name or row.scope_key!=mapping
        or row.snapshot_digest!=snap.content_digest or rules.fingerprint(result,owner.name,company.name,
        str(cfg.modified),snap.name,snap.content_digest,mapping)!=row.request_digest):
        raise ValueError("Frozen approval changed")
    selection={"request":row.name,"digest":row.request_digest,"customer":owner.name,"company":company.name,
        "configuration":cfg.name,"mapping":mapping,"target":row.target_key,"generation":conn.connection_generation,
        "environment":conn.environment,"realm":conn.realm_id}
    return selection,result["change"],conn


@frappe.whitelist(methods=["POST"])
def prepare(master_request,confirmation):
    probe._admin()
    if confirmation!="READ_ONLY_ONLINE_MASTER_PREFLIGHT":
        frappe.throw("Confirm read-only validation.",frappe.ValidationError)
    with probe._lock():
        sel,change,connection=drafts._validate(_selection,master_request)
        from . import online_licensing
        def inspect():
            bearer=drafts._validate(online._access,connection)
            return drafts._validate(policy.check,change,sel["environment"],sel["realm"],bearer)
        result=online_licensing.lookup(customer=sel["customer"],company_scope=sel["company"],
            connection=connection,purpose="master_preflight",details=sel,invoke=inspect)
    with probe._lock():
        current,approved,_=drafts._validate(_selection,master_request)
        if current!=sel or approved!=change:
            frappe.throw("Approval or connection changed during lookup.",frappe.ValidationError)
        scope=Scope(sel["customer"],"quickbooks_online",sel["mapping"],change["kind"],sel["target"])
        operation=rules.fingerprint("online-master-export-v1",store.scope_key(scope),sel["digest"])
        journal=store.ensure(operation,scope)
        if journal.state!="Pending":
            frappe.throw("Previous operation requires reconciliation.",frappe.ValidationError)
        result.update(candidate_digest=rules.fingerprint(change["candidate"]),request_digest=sel["digest"])
        name=rules.fingerprint("online-master-preflight",sel["request"],result)
        if not frappe.db.exists(DOCTYPE,name):
            c._insert(DOCTYPE,name,{"master_request":master_request,"configuration":sel["configuration"],
                "customer":sel["customer"],"company_scope":sel["company"],"request_digest":sel["digest"],
                "operation_key":operation,"candidate_digest":result["candidate_digest"],"checked_at":now_datetime(),
                "result_json":json.dumps(result)})
        frappe.db.commit()
        return {**result,"name":name,"operation_key":operation,"journal_state":"Pending"}
