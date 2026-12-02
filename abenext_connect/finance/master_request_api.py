"""Persistent Desktop master proposals with independent accounting review."""
import hashlib
import json
import secrets
import frappe
from frappe.utils import now_datetime
from . import desktop_probe as probe, desktop_registration as registration
from . import snapshot_api as snapshots, master_import as importer
from . import master_changes as m, master_request_policy as policy
from abenext_connect import customer_api as c
from abenext_connect.intelligence import approval_api as approvals, approval_policy as rules, draft_api as drafts

DOCTYPE="Abenext Connect Master Request"


def _snapshot(configuration,snapshot):
    cfg,company,owner=registration._scope(configuration)
    if not probe._valid(snapshot,64):
        raise ValueError("Invalid snapshot")
    row=frappe.get_doc(snapshots.DOCTYPE,snapshot)
    if row.configuration!=cfg.name or row.configuration_modified!=str(cfg.modified):
        raise ValueError("Snapshot belongs to another configuration revision")
    reg=frappe.get_doc(registration.DOCTYPE,registration._name(cfg.name))
    if not registration._current(reg):
        raise ValueError("Current permanent Desktop registration required")
    rows=json.loads(row.rows_json);counts=json.loads(row.counts_json)
    if not isinstance(rows,list) or len(rows)>importer.MAX_ROWS or hashlib.sha256(importer.canonical_rows(rows)).hexdigest()!=row.content_digest:
        raise ValueError("Snapshot checksum differs")
    # Existing snapshot scope encodes path, company name and selected types.
    expected=snapshots._scope({"configuration":cfg.name,"expected_path":reg.company_file,
        "expected":cfg.company_hint,"import_state":{"kinds":list(counts)}})
    if row.scope_key!=expected:
        raise ValueError("Snapshot belongs to a different company file mapping")
    return cfg,company,owner,row,rows,counts


@frappe.whitelist(methods=["GET"])
def available(configuration):
    probe._admin()
    cfg,company,owner=registration._scope(configuration)
    rows=frappe.get_all(snapshots.DOCTYPE,filters={"configuration":cfg.name,"configuration_modified":str(cfg.modified)},
        fields=["name","captured_at","row_count"],order_by="creation desc",limit_page_length=20)
    result=[]
    for row in rows:
        try:_snapshot(cfg.name,row.name)
        except (ValueError,frappe.DoesNotExistError,frappe.ValidationError,frappe.PermissionError):continue
        result.append(row)
    return result


@frappe.whitelist(methods=["POST"])
def submit(configuration,snapshot,kind,operation,name,source_id="",email="",phone="",account_type="",income_id="",sales_price=""):
    probe._admin()
    with probe._lock():
        cfg,company,owner,snap,rows,counts=drafts._validate(_snapshot,configuration,snapshot)
        assignment=approvals._assignment(cfg.name)
        if not assignment or not approvals._assigned(cfg.name,str(cfg.modified),assignment.reviewer):
            frappe.throw("Assign an independent accounting reviewer first.",frappe.ValidationError)
        scope=m.CompanyScope(cfg.name,company.name)
        ref=secrets.token_hex(16)
        result=drafts._validate(policy.prepare,rows,counts,scope,kind,operation,ref,frappe.session.user,
            name,source_id,email,phone,account_type,income_id,sales_price)
        target=rules.fingerprint(company.name,snap.scope_key,kind,source_id if operation=="Mod" else name.strip().casefold())
        if frappe.db.exists(DOCTYPE,{"target_key":target,"status":["in",["Pending Approval","Approved - blocked"]]}):
            frappe.throw("An active proposal already exists for this target.",frappe.ValidationError)
        request=rules.fingerprint("master-request",company.name,ref)
        frozen=rules.fingerprint(result,owner.name,company.name,str(cfg.modified),snap.name,snap.content_digest,snap.scope_key)
        row=c._insert(DOCTYPE,request,{"configuration":cfg.name,"customer":owner.name,"company_scope":company.name,
            "configuration_revision":str(cfg.modified),"snapshot":snap.name,"snapshot_digest":snap.content_digest,
            "scope_key":snap.scope_key,"request_digest":frozen,"request_json":json.dumps(result),
            "target_key":target,"requested_by":frappe.session.user,"requested_at":now_datetime(),
            "reviewer":assignment.reviewer,"status":"Pending Approval"})
        frappe.db.commit()
        return _view(row)


def _view(row):
    result=json.loads(row.request_json)
    return {"name":row.name,"configuration":row.configuration,"status":row.status,
        "proposal":result["change"],"reviewer":row.reviewer,"requested_at":str(row.requested_at),
        "decision_note":row.decision_note or "","dispatch_enabled":False}


def _read(name):
    row=c._get(DOCTYPE,name)
    actor=frappe.session.user
    if actor!="Administrator" and not (actor==row.reviewer and approvals._assigned(row.configuration,row.configuration_revision,actor)):
        frappe.throw("Master request access denied.",frappe.PermissionError)
    return row


@frappe.whitelist(methods=["GET"])
def queue():
    actor=frappe.session.user
    if actor!="Administrator" and not approvals._enabled(actor):
        frappe.throw("Sign in as assigned reviewer.",frappe.PermissionError)
    filters={} if actor=="Administrator" else {"reviewer":actor}
    rows=frappe.get_all(DOCTYPE,filters=filters,fields=["name","configuration","configuration_revision"],order_by="creation desc",limit_page_length=100)
    return [_view(_read(row.name)) for row in rows if actor=="Administrator" or approvals._assigned(row.configuration,row.configuration_revision,actor)]


@frappe.whitelist(methods=["POST"])
def decide(name,decision,note):
    if decision not in ("Approved - blocked","Rejected"):
        frappe.throw("Invalid decision.",frappe.ValidationError)
    note=drafts._validate(rules.valid_note,note)
    with probe._lock():
        row=_read(name);actor=frappe.session.user
        if row.status!="Pending Approval" or not rules.independent(actor,row.requested_by,row.reviewer) or not approvals._assigned(row.configuration,row.configuration_revision,actor):
            frappe.throw("Independent assigned reviewer required.",frappe.PermissionError)
        cfg,company,owner,snap,rows,counts=drafts._validate(_snapshot,row.configuration,row.snapshot)
        result=json.loads(row.request_json)
        if row.customer!=owner.name or row.company_scope!=company.name or row.scope_key!=snap.scope_key or row.snapshot_digest!=snap.content_digest or rules.fingerprint(result,owner.name,company.name,str(cfg.modified),snap.name,snap.content_digest,snap.scope_key)!=row.request_digest:
            frappe.throw("Frozen evidence changed.",frappe.ValidationError)
        frappe.db.set_value(DOCTYPE,row.name,{"status":decision,"decided_by":actor,"decided_at":now_datetime(),"decision_note":note})
        frappe.db.commit()
        return _view(frappe.get_doc(DOCTYPE,row.name))
