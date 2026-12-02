"""Private immutable reference lookup evidence for approved reviews."""
import json
import frappe
from frappe.utils import now_datetime
from . import desktop_probe as probe
from . import snapshot_api as snapshots
from . import master_preview as preview
from . import transaction_lookup as lookup
from abenext_connect.intelligence import approval_api as approvals
from abenext_connect.intelligence import approval_policy as rules

DOCTYPE="Abenext Connect QB Transaction Check"


def check_review(name,cfg,company_file):
    if not probe._valid(name,64):
        raise ValueError("Select an approved review")
    row=frappe.get_doc(approvals.REVIEW,name)
    if (row.configuration!=cfg.name or row.configuration_revision!=str(cfg.modified)
            or row.status!="Approved for review" or row.decided_by!=row.reviewer
            or not rules.independent(row.decided_by,row.submitted_by,row.reviewer)
            or not approvals._assigned(cfg.name,str(cfg.modified),row.reviewer)):
        raise ValueError("Current independently approved review required")
    payload=json.loads(row.review_payload)
    validation=json.loads(row.validation_payload)
    digest=rules.freeze(payload,row.configuration,row.draft_revision,row.source_digest,row.snapshot or "",validation)
    if digest!=row.review_digest or not row.snapshot or not validation.get("transaction_digest"):
        raise ValueError("Validated frozen Invoice/Bill required")
    snap=frappe.get_doc(snapshots.DOCTYPE,row.snapshot)
    if snap.configuration!=cfg.name or snap.configuration_modified!=str(cfg.modified):
        raise ValueError("Snapshot company differs")
    scope=snapshots._scope({"configuration":cfg.name,"expected_path":preview.canonical_file(company_file),
                            "expected":cfg.company_hint,"import_state":{"kinds":list(json.loads(snap.counts_json))}})
    if scope!=snap.scope_key:
        raise ValueError("Company file must match approved master snapshot")
    return {"review":row.name,"digest":digest,"target":lookup.target(payload)}


def validate_session(state):
    cfg=frappe.get_doc(probe.DOCTYPE,state["configuration"])
    if str(cfg.modified)!=state["configuration_modified"]:
        raise ValueError("Configuration changed")
    current=check_review(state["transaction_check"]["review"],cfg,state["expected_path"])
    if current!=state["transaction_check"]:
        raise ValueError("Review changed")
    return current


def persist(state,result):
    current=validate_session(state)
    key=rules.fingerprint(current["review"],state["ref"])
    if not frappe.db.exists(DOCTYPE,key):
        frappe.get_doc({"doctype":DOCTYPE,"name":key,"review":current["review"],
             "configuration":state["configuration"],"review_digest":current["digest"],
             "checked_at":now_datetime(),"result_json":json.dumps(result)}).insert(ignore_permissions=True,set_name=key)
        frappe.db.commit()
    return key


@frappe.whitelist(methods=["GET"])
def history(review):
    probe._admin()
    row=approvals._read(review)
    records=frappe.get_all(DOCTYPE,filters={"review":row.name,"review_digest":row.review_digest},
                            fields=["name","checked_at","result_json"],order_by="creation desc",limit_page_length=20)
    return [{"name":r.name,"checked_at":str(r.checked_at),"result":json.loads(r.result_json)} for r in records]


@frappe.whitelist(methods=["GET"])
def available(configuration):
    probe._admin()
    cfg=frappe.get_doc(probe.DOCTYPE,configuration)
    rows=frappe.get_all(approvals.REVIEW,filters={"configuration":cfg.name,
        "configuration_revision":str(cfg.modified),"status":"Approved for review"},
        fields=["name","review_payload","validation_payload"],order_by="creation desc",limit_page_length=100)
    output=[]
    for row in rows:
        try:
            selection=lookup.target(json.loads(row.review_payload))
            if json.loads(row.validation_payload).get("transaction_digest"):
                output.append({"name":row.name,"kind":selection["kind"],"reference":selection["reference"]})
        except ValueError:
            continue
    return output
