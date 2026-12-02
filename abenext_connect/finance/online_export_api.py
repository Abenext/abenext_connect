"""Prepare immutable Online posting candidate, never dispatch.

Stable identity and journal reservation prevent separate plans for one
company/document number from becoming unrelated future operations.
"""
import json
import frappe
from frappe.utils import now_datetime
from . import desktop_probe as probe
from . import online_api as online
from . import online_review as engine
from . import online_snapshot_access as snapshots
from abenext_connect.intelligence import approval_api as approvals
from abenext_connect.intelligence import approval_policy as rules
from abenext_connect.intelligence import draft_api as drafts
from abenext_connect.sync import store
from abenext_connect.sync.reconcile import Scope

DOCTYPE="Abenext Connect Online Export Plan"


def _view(row):
    candidate=json.loads(row.candidate_json)
    return {"name":row.name,"review":row.review,"operation_key":row.operation_key,
            "reference":candidate["reference"],"entity":candidate["entity"],"total":candidate["total"],
            "currency":candidate["currency"],"state":row.state,"prepared_at":str(row.prepared_at),
            "dispatch_enabled":False,"duplicate_check":json.loads(row.duplicate_json)}


@frappe.whitelist(methods=["GET"])
def available(configuration):
    cfg,company,owner=online._context(configuration)
    rows=frappe.get_all(approvals.REVIEW,filters={"configuration":cfg.name,
        "configuration_revision":str(cfg.modified),"status":"Approved for review"},
        fields=["name","draft","validation_payload"],order_by="creation desc",limit_page_length=100)
    return [{"name":r.name,"draft":r.draft} for r in rows if json.loads(r.validation_payload).get("provider")=="Online"]


@frappe.whitelist(methods=["POST"])
def prepare(review,confirmation):
    probe._admin()
    if confirmation!="PREPARE_ONLINE_BLOCKED_ONLY":
        frappe.throw("Confirm preparation only.",frappe.ValidationError)
    with probe._lock():
        row=approvals._read(review)
        cfg,company,owner=online._context(row.configuration)
        connection=online._doc(cfg,company,owner)
        doc=drafts._doc(row.draft)
        if (row.status!="Approved for review" or doc.review_status!=row.status
                or row.decided_by!=row.reviewer or not rules.independent(row.decided_by,row.submitted_by,row.reviewer)
                or not approvals._assigned(cfg.name,str(cfg.modified),row.reviewer)
                or row.configuration_revision!=str(cfg.modified) or doc.configuration!=cfg.name
                or doc.configuration_revision!=row.configuration_revision or doc.content_digest!=row.source_digest
                or int(doc.review_revision)!=row.draft_revision):
            frappe.throw("Current independent approval required.",frappe.PermissionError)
        validation=json.loads(row.validation_payload)
        payload=json.loads(row.review_payload)
        if (validation.get("provider")!="Online" or row.snapshot
                or rules.freeze(payload,cfg.name,row.draft_revision,row.source_digest,"",validation)!=row.review_digest
                or rules.freeze(json.loads(doc.review_payload),cfg.name,row.draft_revision,row.source_digest,"",validation)!=row.review_digest):
            frappe.throw("Frozen Online review differs.",frappe.ValidationError)
        try:
            snapshot,records=snapshots.load(doc,validation["online_snapshot"])
            if (snapshot.content_digest!=validation["snapshot_digest"] or snapshot.realm_id!=validation.get("realm_id")
                or snapshot.environment!=validation.get("environment")):
                raise ValueError("Snapshot changed")
            candidate=engine.prepare(payload,cfg.name,row.source_digest,row.submitted_by,records)
            if candidate["transaction_digest"]!=validation["transaction_digest"]:
                raise ValueError("Transaction digest differs")
            bearer=online._access(connection)
            check=engine.check_duplicate(connection.environment,connection.realm_id,bearer,candidate)
            if check["matches"]:
                raise ValueError("Possible duplicate transaction; no plan prepared")
        except (ValueError,KeyError) as exc:
            frappe.throw(str(exc),frappe.ValidationError)
        if not approvals._current(cfg.name,row.configuration_revision):
            frappe.throw("Configuration changed.",frappe.ValidationError)
        mapping=rules.fingerprint(connection.environment,connection.realm_id)
        logical=rules.fingerprint(candidate["entity"],candidate["reference"].casefold())
        scope=Scope(owner.name,"quickbooks_online",mapping,candidate["entity"],logical)
        operation=rules.fingerprint("online-create-v1",store.scope_key(scope))
        name=rules.fingerprint("online-plan-v1",operation,row.review_digest)
        if frappe.db.exists(DOCTYPE,name):
            return _view(frappe.get_doc(DOCTYPE,name))
        if frappe.db.exists(DOCTYPE,{"operation_key":operation}):
            frappe.throw("Another plan exists for this document number. Review conflict.",frappe.ValidationError)
        op=store.ensure(operation,scope)
        if op.state!="Pending":
            frappe.throw("Existing operation requires reconciliation.",frappe.ValidationError)
        plan=frappe.get_doc({"doctype":DOCTYPE,"name":name,"review":row.name,"configuration":cfg.name,
            "customer":owner.name,"company_scope":company.name,"review_digest":row.review_digest,
            "operation_key":operation,"candidate_json":json.dumps(candidate),"duplicate_json":json.dumps(check),
            "prepared_at":now_datetime(),"prepared_by":frappe.session.user,"state":"Prepared - blocked"})
        plan.insert(ignore_permissions=True,set_name=name)
        frappe.db.commit()
        return _view(plan)


@frappe.whitelist(methods=["GET"])
def history(configuration):
    cfg,company,owner=online._context(configuration)
    rows=frappe.get_all(DOCTYPE,filters={"configuration":cfg.name,"company_scope":company.name,
        "customer":owner.name},fields=["name"],order_by="creation desc",limit_page_length=50)
    return [_view(frappe.get_doc(DOCTYPE,r.name)) for r in rows]
