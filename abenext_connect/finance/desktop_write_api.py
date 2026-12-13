"""Reserve one stable Desktop create operation. No provider write or QWC change."""
import json
import frappe
from frappe.utils import now_datetime,get_datetime
from abenext_connect import customer_api as c
from abenext_connect.licensing_v2 import guard
from abenext_connect.intelligence import approval_api as approvals,approval_policy as rules
from abenext_connect.sync import store
from abenext_connect.sync.reconcile import Scope
from . import desktop_probe as probe,desktop_registration as registration
from . import transaction_check_api as checks,export_preview_api as previews,transaction_export as exporter

DOCTYPE="Abenext Connect Desktop Write Plan"

def _view(row):
    return {"name":row.name,"reference":row.reference,"operation":row.operation,
            "journal_state":frappe.db.get_value(store.DOCTYPE,row.operation_key,"state"),
            "prepared_at":str(row.prepared_at),"remote_id":row.remote_id or "","remote_revision":row.remote_revision or "","dispatch_enabled":False}

@frappe.whitelist(methods=["POST"])
def reserve(configuration,review,confirmation):
    probe._admin()
    if confirmation!="RESERVE_DESKTOP_CREATE_ONLY":
        frappe.throw("Confirm reservation only; no posting.",frappe.ValidationError)
    if not probe._valid(review,64):frappe.throw("Select approved review.",frappe.ValidationError)
    cfg,company,owner=registration._scope(configuration)
    guard.require_scope("connect.finance",owner.name,company.name)
    selected=approvals._read(review)
    if selected.configuration!=cfg.name:
        frappe.throw("Review company differs.",frappe.PermissionError)
    preview=previews.prepare(review,"PREPARE_BLOCKED_DRY_RUN")
    with probe._lock():
        cfg,company,owner=registration._scope(configuration)
        reg=frappe.get_doc(registration.DOCTYPE,registration._name(cfg.name))
        if not registration._current(reg):raise ValueError("Current Desktop registration required")
        current=checks.check_review(review,cfg,reg.company_file)
        row=approvals._read(review)
        draft=frappe.get_doc("Abenext Connect Document Draft",row.draft)
        validation=json.loads(row.validation_payload)
        payload=json.loads(row.review_payload)
        if (draft.configuration!=cfg.name or draft.configuration_revision!=str(cfg.modified)
            or draft.review_status!=row.status or int(draft.review_revision)!=row.draft_revision
            or draft.content_digest!=row.source_digest
            or rules.freeze(json.loads(draft.review_payload),cfg.name,row.draft_revision,row.source_digest,row.snapshot or "",validation)!=current["digest"]):
            raise ValueError("Current original approval differs")
        saved=frappe.get_doc(previews.DOCTYPE,preview["name"])
        check=frappe.get_doc(checks.DOCTYPE,saved.duplicate_check)
        age=(now_datetime()-get_datetime(check.checked_at)).total_seconds()
        if (saved.review!=row.name or saved.configuration!=cfg.name or saved.review_digest!=current["digest"]
            or check.review!=row.name or check.configuration!=cfg.name or check.review_digest!=current["digest"]
            or not 0<=age<=previews.MAX_AGE_SECONDS or not exporter.no_match(json.loads(check.result_json))):
            raise ValueError("Fresh duplicate check required")
        candidate=exporter.prepare(payload,cfg.name,row.source_digest,row.submitted_by,saved.request_ref)
        if (candidate!=json.loads(saved.candidate_json) or candidate["xml_digest"]!=saved.request_digest
            or candidate["transaction_digest"]!=validation.get("transaction_digest")):
            raise ValueError("Frozen candidate differs")
        # Independent of changing duplicate-check and review record IDs.
        mapping=rules.fingerprint(company.name,reg.company_file,cfg.company_hint.casefold())
        logical=rules.fingerprint(candidate["operation"],candidate["reference"].casefold())
        scope=Scope(owner.name,"quickbooks_desktop",mapping,candidate["operation"],logical)
        operation=rules.fingerprint("desktop-create-v1",store.scope_key(scope))
        name=rules.fingerprint("desktop-write-plan-v1",operation,row.review_digest)
        other=frappe.db.get_value(DOCTYPE,{"operation_key":operation},"name")
        if other and other!=name:raise ValueError("Another plan reserves this document number")
        op=store.ensure(operation,scope)
        if frappe.db.exists(DOCTYPE,name):
            existing=c._get(DOCTYPE,name)
            if (existing.customer!=owner.name or existing.company_scope!=company.name or existing.configuration_revision!=str(cfg.modified)
                or existing.registration_generation!=reg.generation):
                raise ValueError("Existing plan requires operator review")
            frappe.db.commit()
            return _view(existing)
        if op.state!="Pending":raise ValueError("Existing operation requires reconciliation")
        doc=c._insert(DOCTYPE,name,{"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
            "configuration_revision":str(cfg.modified),"review":row.name,"review_digest":row.review_digest,
            "preview":saved.name,"registration":reg.name,"registration_generation":reg.generation,"company_file":reg.company_file,
            "operation_key":operation,"reference":candidate["reference"],"operation":candidate["operation"],
            "request_digest":candidate["xml_digest"],"prepared_at":now_datetime(),"prepared_by":frappe.session.user})
        frappe.db.commit()
        return _view(doc)

@frappe.whitelist(methods=["GET"])
def history(configuration):
    probe._admin()
    cfg,company,owner=registration._scope(configuration)
    rows=frappe.get_all(DOCTYPE,filters={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
        "configuration_revision":str(cfg.modified)},fields=["name"],order_by="creation desc",limit_page_length=100)
    return {"plans":[_view(c._get(DOCTYPE,r.name)) for r in rows],
        "entitled":guard.scoped_available("connect.finance",owner.name,company.name),
        "dispatch_enabled":False,"reason":"Write session, live defaults, central authorization and provider acceptance remain unverified."}
