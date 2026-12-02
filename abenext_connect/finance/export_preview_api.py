"""Persist a deterministic blocked dry-run candidate for an approved document.

No method returns executable QBXML, dispatches it, grants an entitlement,
or changes accounting review status. Administrator diagnostic only.
"""
import json
import frappe
from frappe.utils import now_datetime, get_datetime
from . import desktop_probe as probe
from . import transaction_check_api as checks
from . import transaction_export as exporter
from abenext_connect.intelligence import approval_api as approvals
from abenext_connect.intelligence import approval_policy as rules

DOCTYPE="Abenext Connect QB Export Preview"
MAX_AGE_SECONDS=900


def _metadata(doc):
    candidate=json.loads(doc.candidate_json)
    return {"name":doc.name,"review":doc.review,"state":doc.state,
            "prepared_at":str(doc.prepared_at),"operation":candidate["operation"],
            "reference":candidate["reference"],"total":candidate["total"],
            "currency":candidate["currency"],"line_count":candidate["line_count"],
            "request_digest":doc.request_digest,"dispatch_enabled":False,
            "blockers":candidate["blockers"]}


@frappe.whitelist(methods=["POST"])
def prepare(review, confirmation):
    probe._admin()
    if confirmation!="PREPARE_BLOCKED_DRY_RUN":
        frappe.throw("Confirm dry-run only.",frappe.ValidationError)
    with probe._lock():
        row=approvals._read(review)
        if (row.status!="Approved for review" or row.decided_by!=row.reviewer
                or not rules.independent(row.decided_by,row.submitted_by,row.reviewer)
                or not approvals._current(row.configuration,row.configuration_revision)
                or not approvals._assigned(row.configuration,row.configuration_revision,row.reviewer)):
            frappe.throw("Current independent approval required.",frappe.ValidationError)
        draft=frappe.get_doc("Abenext Connect Document Draft",row.draft)
        if (draft.review_status!=row.status or int(draft.review_revision)!=row.draft_revision
                or draft.content_digest!=row.source_digest or draft.configuration!=row.configuration):
            frappe.throw("Original review changed.",frappe.ValidationError)
        cfg=frappe.get_doc(probe.DOCTYPE,row.configuration)
        if cfg.provider!="Desktop":
            frappe.throw("Desktop dry-run only.",frappe.ValidationError)
        payload=json.loads(row.review_payload)
        validation=json.loads(row.validation_payload)
        frozen=rules.freeze(payload,row.configuration,row.draft_revision,row.source_digest,row.snapshot or "",validation)
        if frozen!=row.review_digest or not validation.get("transaction_digest") or not row.snapshot:
            frappe.throw("Validated frozen Invoice/Bill required.",frappe.ValidationError)
        records=frappe.get_all(checks.DOCTYPE,filters={"review":row.name,"review_digest":frozen,
            "configuration":row.configuration},fields=["name","checked_at","result_json"],
            order_by="creation desc",limit_page_length=1)
        if not records:
            frappe.throw("Perform the read-only QuickBooks duplicate check first.",frappe.ValidationError)
        check=records[0]
        age=(now_datetime()-get_datetime(check.checked_at)).total_seconds()
        if not 0<=age<=MAX_AGE_SECONDS or not exporter.no_match(json.loads(check.result_json)):
            frappe.throw("Latest duplicate check is stale or has a possible match.",frappe.ValidationError)
        key=rules.fingerprint(row.name,frozen,check.name,"dry-run-v1")
        if frappe.db.exists(DOCTYPE,key):
            return _metadata(frappe.get_doc(DOCTYPE,key))
        # Stable request ref: repeated dry runs cannot create a second preview
        # for the same evidence. This reference is never used for dispatch.
        try:
            candidate=exporter.prepare(payload,row.configuration,row.source_digest,row.submitted_by,key[:32])
        except ValueError as exc:
            frappe.throw(str(exc),frappe.ValidationError)
        if candidate["transaction_digest"]!=validation["transaction_digest"]:
            frappe.throw("Transaction validation evidence changed.",frappe.ValidationError)
        doc=frappe.get_doc({"doctype":DOCTYPE,"name":key,"review":row.name,
            "configuration":row.configuration,"duplicate_check":check.name,
            "review_digest":frozen,"request_digest":candidate["xml_digest"],
            "request_ref":candidate["request_ref"],"prepared_at":now_datetime(),
            "prepared_by":frappe.session.user,"state":"Dry run - blocked",
            "candidate_json":json.dumps(candidate,ensure_ascii=False)})
        doc.insert(ignore_permissions=True,set_name=key)
        frappe.db.commit()
        return _metadata(doc)


@frappe.whitelist(methods=["GET"])
def history(review):
    probe._admin()
    row=approvals._read(review)
    records=frappe.get_all(DOCTYPE,filters={"review":row.name,"configuration":row.configuration},
                            fields=["name"],order_by="creation desc",limit_page_length=20)
    return [_metadata(frappe.get_doc(DOCTYPE,r.name)) for r in records]
