"""Company-scoped diagnostic approval queue. No provider writes or entitlement grants."""
import json
import frappe
from frappe.utils import now_datetime

from abenext_connect.finance import desktop_probe as probe
from abenext_connect.finance import snapshot_api as snapshots
from abenext_connect.finance.master_import import canonical_rows, MAX_ROWS
from . import draft_api as drafts
from . import draft_policy as policy
from . import approval_policy as rules
import hashlib

ASSIGNMENT = "Abenext Connect Review Assignment"
REVIEW = "Abenext Connect Accounting Review"


def _user():
    return frappe.session.user


def _enabled(user):
    return user not in ("Guest", "Administrator", None, "") and bool(frappe.db.get_value("User", user, "enabled"))


def _assignment(cfg):
    return frappe.db.get_value(ASSIGNMENT, rules.fingerprint(cfg), ["reviewer","enabled","configuration_revision"], as_dict=True)


def _current(cfg, revision):
    return str(frappe.db.get_value(probe.DOCTYPE,cfg,"modified")) == revision


def _assigned(cfg, revision, actor):
    row = _assignment(cfg)
    return bool(row and row.enabled and row.reviewer == actor
                and row.configuration_revision == revision and _enabled(actor)
                and _current(cfg, revision))


def _read(name):
    if not probe._valid(name,64):
        frappe.throw("Invalid review reference.",frappe.ValidationError)
    row = frappe.get_doc(REVIEW,name)
    if _user() != "Administrator" and not (
        row.reviewer == _user() and _assigned(row.configuration,row.configuration_revision,_user())
    ):
        frappe.throw("Review access denied.",frappe.PermissionError)
    return row


def _metadata(row):
    return {"name":row.name,"draft":row.draft,"configuration":row.configuration,
            "revision":row.draft_revision,"status":row.status,"reviewer":row.reviewer,
            "submitted_at":str(row.submitted_at),"submitted_by":row.submitted_by,
            "decided_by":row.decided_by or "", "decided_at":str(row.decided_at or ""),
            "decision_note":row.decision_note or ""}


@frappe.whitelist(methods=["POST"])
def assign(configuration, reviewer):
    cfg = drafts._config(configuration)
    if not _enabled(reviewer):
        frappe.throw("Select an existing enabled user other than Administrator or Guest.",frappe.ValidationError)
    with probe._lock():
        key = rules.fingerprint(cfg.name)
        if (frappe.db.exists(REVIEW,{"configuration":cfg.name,"status":"Pending Approval"})
            or frappe.db.exists("Abenext Connect Master Request",{"configuration":cfg.name,"status":"Pending Approval"})):
            frappe.throw("Resolve pending reviews before changing assignment.",frappe.ValidationError)
        values = {"configuration":cfg.name,"configuration_revision":str(cfg.modified),
                  "reviewer":reviewer,"enabled":1,"assigned_by":_user(),"assigned_at":now_datetime()}
        if frappe.db.exists(ASSIGNMENT,key):
            frappe.db.set_value(ASSIGNMENT,key,values)
        else:
            frappe.get_doc({"doctype":ASSIGNMENT,"name":key,**values}).insert(ignore_permissions=True,set_name=key)
        frappe.db.commit()
    return {"reviewer":reviewer}


@frappe.whitelist(methods=["POST"])
def revoke(configuration):
    cfg = drafts._config(configuration)
    with probe._lock():
        key = rules.fingerprint(cfg.name)
        if frappe.db.exists(ASSIGNMENT,key):
            frappe.db.set_value(ASSIGNMENT,key,"enabled",0)
        frappe.db.commit()
    return {"enabled":False}


@frappe.whitelist(methods=["GET"])
def assignment(configuration):
    cfg = drafts._config(configuration)
    row = _assignment(cfg.name)
    return {"reviewer":row.reviewer if row else "",
            "enabled":bool(row and row.enabled and row.configuration_revision == str(cfg.modified) and _enabled(row.reviewer))}


def _snapshot(doc, name):
    if not name:
        return None
    if not probe._valid(name,64):
        raise ValueError("Invalid snapshot reference.")
    row = frappe.get_doc(snapshots.DOCTYPE,name)
    if row.configuration != doc.configuration or row.configuration_modified != doc.configuration_revision:
        raise ValueError("Snapshot company or configuration revision differs.")
    data = json.loads(row.rows_json)
    if not isinstance(data,list) or len(data)>MAX_ROWS or hashlib.sha256(canonical_rows(data)).hexdigest()!=row.content_digest:
        raise ValueError("Snapshot integrity check failed.")
    return data


def _validation(doc,snapshot):
    payload=json.loads(doc.review_payload)
    policy.require_invoice_ready(payload)
    cfg=frappe.get_doc(probe.DOCTYPE,doc.configuration)
    if cfg.provider=="Online":
        if payload["kind"] in ("Sales Invoice","Vendor Bill"):
            from abenext_connect.finance import online_snapshot_access, online_review
            row,records=online_snapshot_access.load(doc,snapshot)
            candidate=online_review.prepare(payload,doc.configuration,doc.content_digest,_user(),records)
            return {"mode":"Online service-item arithmetic and snapshot identity","provider":"Online",
                    "online_snapshot":row.name,"snapshot_digest":row.content_digest,
                    "realm_id":row.realm_id,"environment":row.environment,
                    "posting_enabled":False,"transaction_digest":candidate["transaction_digest"],
                    "duplicate_key":rules.fingerprint(doc.configuration,payload["kind"],candidate["party"],candidate["reference"].casefold()),
                    "warnings":["Online snapshot is not live verified. Tax, currency, account defaults and duplicate lookup remain."]}
        # A selected snapshot is not used for review-only schemas. Do not
        # reject a valid bank balance check merely because the UI selected one.
        return rules.validate(payload,doc.configuration,doc.content_digest,_user(),None)
    return rules.validate(payload,doc.configuration,doc.content_digest,_user(),_snapshot(doc,snapshot))


def _draft_duplicates(doc, kind, fields):
    identity = rules.invoice_identity(kind, fields)
    reference = rules.invoice_reference(kind, fields)
    if reference is None:
        return {"matches": [], "checked": False, "count": 0, "more": False,
                "reference_checked": False, "reference_matches": [], "reference_count": 0}
    rows = frappe.get_all(drafts.DOCTYPE, filters={
        "configuration": doc.configuration, "configuration_revision": doc.configuration_revision,
        "document_type": ["in", ["Sales Invoice", "Vendor Bill", "Invoice (direction unverified)"]],
        "name": ["!=", doc.name], "library_recycled_at": ["is", "not set"]},
        fields=["name","original_name","library_name","review_status","review_payload"],
        order_by="modified desc, name asc",limit_page_length=201)
    matches, references = [], []
    for row in rows[:200]:
        try:
            payload=json.loads(row.review_payload or "{}")
            other_kind, other_fields = payload.get("kind"), payload.get("fields") or {}
            entry = {"name":row.name,"filename":row.library_name or row.original_name,"status":row.review_status}
            if identity is not None and rules.invoice_identity(other_kind, other_fields) == identity:
                matches.append(entry)
            elif rules.invoice_reference(other_kind, other_fields) == reference:
                references.append(entry)
        except (TypeError, ValueError, AttributeError):
            continue
    return {"matches":matches[:20],"count":len(matches),"checked":identity is not None,"more":len(rows)>200,
            "reference_checked":True,"reference_matches":references[:20],"reference_count":len(references)}


@frappe.whitelist(methods=["POST"])
def check_duplicates(name, kind, values):
    doc=drafts._doc(name)
    if not _current(doc.configuration,doc.configuration_revision):
        frappe.throw("Company configuration changed.",frappe.ValidationError)
    clean=drafts._validate(policy.normalize_review,kind,values,[])
    return _draft_duplicates(doc,kind,clean["fields"])


@frappe.whitelist(methods=["GET"])
def validate_saved(name, snapshot=""):
    doc = drafts._doc(name)
    if not _current(doc.configuration,doc.configuration_revision):
        frappe.throw("Company configuration changed.",frappe.ValidationError)
    result = drafts._validate(_validation,doc,snapshot)
    duplicate = result["duplicate_key"]
    result["local_duplicate"] = bool(duplicate and frappe.db.exists(REVIEW,{
        "duplicate_key":duplicate,"status":["in",["Pending Approval","Approved for review"]],"draft":["!=",doc.name]}))
    payload=json.loads(doc.review_payload)
    result["draft_duplicates"]=_draft_duplicates(doc,payload["kind"],payload["fields"])
    return result


def _online_transaction_evidence(doc, snapshot, validation):
    from abenext_connect.finance import online_api, online_snapshot_access, online_review, online_protocol
    cfg, company, owner = online_api._context(doc.configuration)
    connection = online_api._doc(cfg, company, owner)
    snap, records = online_snapshot_access.load(doc, snapshot)
    if snap.content_digest != validation["snapshot_digest"]:
        raise ValueError("Online snapshot changed")
    candidate = online_review.prepare(json.loads(doc.review_payload), doc.configuration, doc.content_digest, _user(), records)
    from abenext_connect.finance import online_licensing
    def inspect():
        bearer = online_api._access(connection)
        online_protocol.company_info(connection.environment, connection.realm_id, bearer, cfg.company_hint)
        return online_review.check_transaction(connection.environment, connection.realm_id, bearer, candidate)
    evidence=online_licensing.lookup(customer=owner.name,company_scope=company.name,
        connection=connection,purpose="transaction_evidence",
        details={"draft":doc.name,"revision":int(doc.review_revision or 0),
                 "snapshot":snap.content_digest,"candidate":rules.fingerprint(candidate)},invoke=inspect)
    if not _current(doc.configuration, doc.configuration_revision):
        raise ValueError("Company configuration changed")
    return {**evidence, "checked_at": str(now_datetime()), "environment": connection.environment,
            "realm_id": connection.realm_id, "draft_revision": int(doc.review_revision or 0),
            "source_digest": doc.content_digest}


@frappe.whitelist(methods=["POST"])
def validate_online(name, expected_revision, snapshot=""):
    drafts._guard()
    with probe._lock():
        doc = drafts._doc(name)
        drafts._validate(policy.require_revision, int(doc.review_revision or 0), expected_revision)
        result = validate_saved(name, snapshot)
        if result.get("provider") == "Online":
            result["online_transaction_check"] = drafts._validate(_online_transaction_evidence, doc, snapshot, result)
        return result


@frappe.whitelist(methods=["POST"])
def submit(name, expected_revision, snapshot="", qc=None, invoice_adjustments=None):
    drafts._guard()
    with probe._lock():
        doc = drafts._doc(name)
        drafts._validate(policy.require_revision,int(doc.review_revision or 0),expected_revision)
        if doc.review_status != "Ready for review" or not _current(doc.configuration,doc.configuration_revision):
            frappe.throw("Save and mark ready using the current configuration first.",frappe.ValidationError)
        drafts._validate(policy.require_ocr_review_state, doc.ocr_status, True)
        grant = _assignment(doc.configuration)
        if not grant or not _assigned(doc.configuration,doc.configuration_revision,grant.reviewer):
            frappe.throw("Assign an enabled independent reviewer first.",frappe.ValidationError)
        if not rules.independent(grant.reviewer,_user(),grant.reviewer):
            frappe.throw("Assign a reviewer other than the submitter.",frappe.ValidationError)
        attestation=drafts._validate(rules.qc_attestation,qc)
        payload = json.loads(doc.review_payload)
        arithmetic=None
        if payload["kind"] in ("Sales Invoice","Vendor Bill","Invoice (direction unverified)"):
            drafts._validate(policy.require_invoice_ready,payload)
            if not isinstance(invoice_adjustments,dict) or set(invoice_adjustments)!={"discount","freight"}:
                frappe.throw("Confirm explicit invoice adjustments, including zero.",frappe.ValidationError)
            arithmetic=drafts._validate(rules.invoice_arithmetic,payload,invoice_adjustments["discount"],invoice_adjustments["freight"])
            if not arithmetic["balanced"]:
                frappe.throw("Invoice arithmetic differs; reconcile before submission.",frappe.ValidationError)
        elif invoice_adjustments is not None:
            frappe.throw("Invoice adjustments apply only to invoices and bills.",frappe.ValidationError)
        if arithmetic and arithmetic["review_only"]:
            # Advanced invoices can be reviewed but cannot receive a dispatch digest.
            identity=rules.invoice_identity(payload["kind"],payload["fields"])
            if not identity:
                frappe.throw("Confirm invoice direction and party.",frappe.ValidationError)
            validation={"mode":"Tax/discount/freight arithmetic review only","posting_enabled":False,
                        "duplicate_key":rules.fingerprint(doc.configuration,*identity),
                        "warnings":["Review only: tax codes, discount treatment, freight and master identities are not validated for posting."]}
        else:
            validation = drafts._validate(_validation,doc,snapshot)
        validation["qc_attestation"]={"checks":attestation,"by":_user(),"revision":expected_revision}
        if arithmetic is not None:
            validation["invoice_arithmetic"]=arithmetic
        possible = _draft_duplicates(doc,payload["kind"],payload["fields"])
        if possible["matches"]:
            validation["warnings"].append("Other saved drafts share this party and invoice reference. Verify before approval.")
        if possible["reference_matches"]:
            validation["warnings"].append("Other invoice drafts share the reference; party or direction differs or is unconfirmed. Investigate potential duplicates.")
        if possible["more"]:
            validation["warnings"].append("Local draft duplicate scan limited to latest 200 invoice drafts.")
        duplicate = validation["duplicate_key"]
        if duplicate and frappe.db.exists(REVIEW,{"duplicate_key":duplicate,"status":["in",["Pending Approval","Approved for review"]]}):
            frappe.throw("A local review with this company, party and reference already exists.",frappe.ValidationError)
        if validation.get("provider") == "Online":
            evidence = drafts._validate(_online_transaction_evidence, doc, snapshot, validation)
            validation["online_transaction_check"] = evidence
            if evidence["matches"]:
                validation["warnings"].append("Existing Online document number found. Review only; duplicate posting is blocked by export preflight.")
            else:
                validation["warnings"].append("No Online document number match reported at submission; not a uniqueness guarantee.")
        key = rules.fingerprint(doc.name,expected_revision)
        if frappe.db.exists(REVIEW,key):
            frappe.throw("This revision already has a review.",frappe.ValidationError)
        desktop_snapshot = "" if frappe.get_doc(probe.DOCTYPE,doc.configuration).provider=="Online" else snapshot
        digest = rules.freeze(payload,doc.configuration,expected_revision,doc.content_digest,desktop_snapshot,validation)
        row = frappe.get_doc({"doctype":REVIEW,"name":key,"draft":doc.name,
              "configuration":doc.configuration,"configuration_revision":doc.configuration_revision,
              "draft_revision":expected_revision,"source_digest":doc.content_digest,
              "review_digest":digest,"review_payload":json.dumps(payload,ensure_ascii=False),
              "snapshot":desktop_snapshot or None,"validation_payload":json.dumps(validation),
              "duplicate_key":duplicate,"submitted_by":_user(),"submitted_at":now_datetime(),
              "reviewer":grant.reviewer,"status":"Pending Approval"})
        row.insert(ignore_permissions=True,set_name=key)
        ocr_evidence = policy.carry_ocr_evidence(doc.ocr_status, doc.ocr_result, doc.content_digest,
                                                 expected_revision, expected_revision)
        frappe.db.set_value(drafts.DOCTYPE,doc.name,{"review_status":"Pending Approval", **ocr_evidence})
        frappe.db.commit()
    return _metadata(row)


@frappe.whitelist(methods=["GET"])
def queue():
    actor = _user()
    if actor == "Guest":
        frappe.throw("Sign in first.",frappe.PermissionError)
    filters = {} if actor == "Administrator" else {"reviewer":actor}
    rows = frappe.get_all(REVIEW,filters=filters,fields=["name","draft","configuration","configuration_revision","draft_revision","status","reviewer","submitted_by","submitted_at","decided_by","decided_at","decision_note"],order_by="creation desc",limit_page_length=100)
    return [_metadata(row) for row in rows if actor=="Administrator" or _assigned(row.configuration,row.configuration_revision,actor)]


@frappe.whitelist(methods=["GET"])
def details(name):
    row = _read(name)
    return {**_metadata(row),"review":json.loads(row.review_payload),
            "validation":json.loads(row.validation_payload),"source_digest":row.source_digest,
            "can_decide":row.status=="Pending Approval" and rules.independent(_user(),row.submitted_by,row.reviewer)}


@frappe.whitelist(methods=["GET"])
def original(name):
    row = _read(name)
    doc = frappe.get_doc(drafts.DOCTYPE,row.draft)
    if doc.content_digest != row.source_digest or doc.configuration != row.configuration:
        frappe.throw("Original no longer matches review.",frappe.ValidationError)
    return drafts._original_response(doc)


@frappe.whitelist(methods=["POST"])
def decide(name, decision, note):
    if decision not in ("Approved for review","Rejected"):
        frappe.throw("Unsupported decision.",frappe.ValidationError)
    note = drafts._validate(rules.valid_note,note)
    with probe._lock():
        row = _read(name)
        if (row.status!="Pending Approval" or not rules.independent(_user(),row.submitted_by,row.reviewer)
                or not _assigned(row.configuration,row.configuration_revision,_user())):
            frappe.throw("Independent assigned reviewer required.",frappe.PermissionError)
        doc = frappe.get_doc(drafts.DOCTYPE,row.draft)
        if (doc.review_status!="Pending Approval" or int(doc.review_revision)!=row.draft_revision
                or doc.configuration != row.configuration or doc.configuration_revision != row.configuration_revision
                or doc.content_digest != row.source_digest or doc.get("library_recycled_at")):
            frappe.throw("Draft changed after submission.",frappe.ValidationError)
        validation = json.loads(row.validation_payload)
        drafts._validate(rules.verify_frozen_decision, json.loads(doc.review_payload), json.loads(row.review_payload),
                         row.configuration, row.draft_revision, row.source_digest, row.snapshot or "", validation, row.review_digest)
        frappe.db.set_value(REVIEW,row.name,{"status":decision,"decided_by":_user(),"decided_at":now_datetime(),"decision_note":note})
        frappe.db.set_value(drafts.DOCTYPE,doc.name,"review_status",decision)
        frappe.db.commit()
        return _metadata(frappe.get_doc(REVIEW,row.name))


@frappe.whitelist(methods=["POST"])
def withdraw(name, note):
    # Administrator can cancel a pending review but cannot approve it.
    drafts._guard()
    note = drafts._validate(rules.valid_note,note)
    with probe._lock():
        row = _read(name)
        doc = frappe.get_doc(drafts.DOCTYPE,row.draft)
        if row.status!="Pending Approval" or doc.review_status!="Pending Approval" or int(doc.review_revision)!=row.draft_revision:
            frappe.throw("Only a current pending review can be withdrawn.",frappe.ValidationError)
        frappe.db.set_value(REVIEW,row.name,{"status":"Rejected","decided_by":_user(),"decided_at":now_datetime(),"decision_note":"Withdrawn: "+note})
        frappe.db.set_value(drafts.DOCTYPE,doc.name,"review_status","Rejected")
        frappe.db.commit()
        return _metadata(frappe.get_doc(REVIEW,row.name))


@frappe.whitelist(methods=["POST"])
def preview_invoice_arithmetic(name, kind, values, rows, discount, freight):
    doc=drafts._doc(name)
    if not _current(doc.configuration,doc.configuration_revision):
        frappe.throw("Company configuration changed.",frappe.ValidationError)
    payload=drafts._validate(policy.normalize_review,kind,values,rows)
    return drafts._validate(rules.invoice_arithmetic,payload,discount,freight)
