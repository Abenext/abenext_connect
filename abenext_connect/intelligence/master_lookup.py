"""Read-only suggestions from an explicitly chosen same-revision snapshot.

Snapshot metadata is not current provider verification. No automatic mapping,
customer data access, fuzzy guessing, or posting.
"""
import json
import hashlib
import unicodedata

import frappe

from abenext_connect.finance import snapshot_api as snapshots
from abenext_connect.finance.master_import import canonical_rows, MAX_ROWS
from . import draft_api as drafts

KINDS = ("Customer", "Vendor", "Account", "Item")


@frappe.whitelist(methods=["GET"])
def list_available(name):
    doc = drafts._doc(name)
    from abenext_connect.finance import online_api
    cfg=frappe.get_doc("Abenext Connect QB Configuration",doc.configuration)
    if cfg.provider=="Online":
        cfg,company,owner=online_api._context(doc.configuration)
        row=online_api._doc(cfg,company,owner)
        if not row.authorized or str(cfg.modified)!=doc.configuration_revision:
            return []
        return frappe.get_all(online_api.SNAPSHOT,filters={"configuration":cfg.name,
            "customer":owner.name,"company_scope":company.name,"configuration_revision":doc.configuration_revision,
            "environment":row.environment,"realm_id":row.realm_id},
            fields=["name","captured_at","row_count"],order_by="creation desc",limit_page_length=20)
    return frappe.get_all(snapshots.DOCTYPE,
                          filters={"configuration": doc.configuration,
                                   "configuration_modified": doc.configuration_revision},
                          fields=["name", "captured_at", "row_count"],
                          order_by="creation desc", limit_page_length=20)


def _normalize(value):
    value = unicodedata.normalize("NFC", value).replace("\u0092", "\u2019").replace("\u2019", "'").replace("\u2018", "'")
    return " ".join(value.casefold().split())


@frappe.whitelist(methods=["GET"])
def search(name, snapshot, kind, query="", exact_id=None):
    doc = drafts._doc(name)
    if kind not in KINDS or not isinstance(query, str) or len(query.strip()) > 140 or len(query.strip()) == 1:
        frappe.throw("Choose master type and enter 2–140 characters or leave search blank.", frappe.ValidationError)
    if exact_id is not None and (kind not in KINDS or query.strip() or not isinstance(exact_id,str) or not 1<=len(exact_id)<=140 or any(ord(ch)<32 or ord(ch)==127 for ch in exact_id)):
        frappe.throw("Invalid exact master ID lookup.", frappe.ValidationError)
    cfg=frappe.get_doc("Abenext Connect QB Configuration",doc.configuration)
    if str(cfg.modified)!=doc.configuration_revision:
        frappe.throw("Company configuration changed.", frappe.ValidationError)
    if cfg.provider=="Online":
        from abenext_connect.finance import online_snapshot_access
        snap,records=drafts._validate(online_snapshot_access.load,doc,snapshot)
        needle=_normalize(query)
        matches=[{"name":r["name"],"list_id":r["id"],"subtype":r["type"],"account_type":r["type"] if kind=="Account" else "",
                  "exact":r["id"]==exact_id if exact_id is not None else _normalize(r["name"])==needle} for r in records if r["kind"]==kind and r["active"] is True and (r["id"]==exact_id if exact_id is not None else needle in _normalize(r["name"]))]
        matches.sort(key=lambda r:(not r["exact"],r["name"].casefold(),r["list_id"]))
        return {"matches":matches[:25],"more":len(matches)>25,"captured_at":str(snap.captured_at),"verified_live":False,"provider":"Online"}
    snap = frappe.get_doc(snapshots.DOCTYPE, snapshot)
    if (snap.configuration != doc.configuration
            or snap.configuration_modified != doc.configuration_revision):
        frappe.throw("Snapshot belongs to another company or revision.", frappe.PermissionError)
    records = json.loads(snap.rows_json)
    if (not isinstance(records, list) or len(records) > MAX_ROWS
            or hashlib.sha256(canonical_rows(records)).hexdigest() != snap.content_digest):
        frappe.throw("Snapshot integrity verification failed.", frappe.ValidationError)
    needle = _normalize(query)
    matches = []
    for record in records:
        if record["kind"] != kind or record["active"] is not True:
            continue
        normalized = _normalize(record["name"])
        if (record["list_id"]==exact_id if exact_id is not None else needle in normalized):
            matches.append({"name":record["name"], "list_id":record["list_id"],
                            "subtype":record["subtype"], "account_type":record["account_type"],
                            "exact":record["list_id"]==exact_id if exact_id is not None else normalized == needle})
    matches.sort(key=lambda r:(not r["exact"], r["name"].casefold(),r["list_id"]))
    return {"matches":matches[:25], "more":len(matches)>25, "captured_at":str(snap.captured_at),
            "verified_live":False}


@frappe.whitelist(methods=["POST"])
def exact_items(name, snapshot, descriptions):
    """Read-only, bounded exact service-item candidates for editable OCR rows."""
    doc = drafts._doc(name)
    if not isinstance(descriptions, list) or len(descriptions)>200 or any(
            not isinstance(value,str) or not 1<=len(value.strip())<=140 for value in descriptions):
        frappe.throw("Invalid item descriptions.", frappe.ValidationError)
    cfg=frappe.get_doc("Abenext Connect QB Configuration",doc.configuration)
    if str(cfg.modified)!=doc.configuration_revision:
        frappe.throw("Company configuration changed.",frappe.ValidationError)
    if cfg.provider=="Online":
        from abenext_connect.finance import online_snapshot_access
        _,records=drafts._validate(online_snapshot_access.load,doc,snapshot)
        id_key, type_key, service = "id", "type", "Service"
    else:
        snap=frappe.get_doc(snapshots.DOCTYPE,snapshot)
        if snap.configuration!=doc.configuration or snap.configuration_modified!=doc.configuration_revision:
            frappe.throw("Snapshot belongs to another company or revision.",frappe.PermissionError)
        records=json.loads(snap.rows_json)
        if (not isinstance(records,list) or len(records)>MAX_ROWS
                or hashlib.sha256(canonical_rows(records)).hexdigest()!=snap.content_digest):
            frappe.throw("Snapshot integrity verification failed.",frappe.ValidationError)
        id_key, type_key, service = "list_id", "subtype", "ItemService"
    index={}
    for row in records:
        if row["kind"]=="Item" and row["active"] is True:
            index.setdefault(_normalize(row["name"]),[]).append(row)
    result=[]
    for description in dict.fromkeys(descriptions):
        matches=index.get(_normalize(description),[])
        if len(matches)==1 and matches[0].get(type_key)==service:
            row=matches[0]
            result.append({"description":description,"name":row["name"],"list_id":row[id_key]})
    return {"matches":result,"verified_live":False}

@frappe.whitelist(methods=["POST"])
def statement_accounts(name, snapshot, kind, values, rows):
    """Read-only suggestions; require two distinct independently approved drafts."""
    from . import approval_api as approvals, approval_policy as rules, draft_policy as policy
    from .statement_mapping import suggest_accounts, restore_row_positions, transaction_candidates
    doc = drafts._doc(name)
    revision = int(doc.review_revision or 0)
    initial = doc.review_status == "Draft" and (revision == 0 or policy.is_initial_ocr_saved(
            doc.review_status, revision, doc.content_digest, doc.ocr_result))
    clean = drafts._validate(policy.normalize_review, kind, values, rows)
    if kind not in ("Bank Statement", "Credit Card Statement"):
        return {"matches": [], "posting_enabled": False}
    cfg = frappe.get_doc("Abenext Connect QB Configuration", doc.configuration)
    if not approvals._current(doc.configuration, doc.configuration_revision):
        frappe.throw("Company configuration changed.", frappe.ValidationError)
    if cfg.provider == "Online":
        from abenext_connect.finance import online_snapshot_access
        _, records = drafts._validate(online_snapshot_access.load, doc, snapshot)
    else:
        records = drafts._validate(approvals._snapshot, doc, snapshot)
    if records is None:
        return {"matches": [], "posting_enabled": False}
    if not initial:
        return {"matches": [], "transaction_candidates": restore_row_positions(transaction_candidates(clean, records, cfg.provider), rows, clean["rows"]), "posting_enabled": False}
    history = frappe.get_all(approvals.REVIEW, filters={"configuration": doc.configuration,
        "configuration_revision": doc.configuration_revision, "status": "Approved for review",
        "draft": ["!=", doc.name]}, fields=["name","draft","draft_revision","source_digest","snapshot",
        "review_payload","validation_payload","review_digest","submitted_by","reviewer","decided_by"],
        order_by="creation desc", limit_page_length=50)
    approved = []
    for entry in history:
        try:
            if not rules.independent(entry.decided_by, entry.submitted_by, entry.reviewer):
                continue
            prior = json.loads(entry.review_payload)
            validation = json.loads(entry.validation_payload)
            if rules.freeze(prior, doc.configuration, entry.draft_revision, entry.source_digest, entry.snapshot or "", validation) != entry.review_digest:
                continue
            if prior["kind"] == kind and validation.get("statement_summary", {}).get("balanced") is True:
                approved.append((entry.draft, prior))
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
    matches = suggest_accounts(clean, approved, records, cfg.provider)
    return {"matches": restore_row_positions(matches, rows, clean["rows"]), "posting_enabled": False,
            "transaction_candidates": restore_row_positions(transaction_candidates(clean, records, cfg.provider), rows, clean["rows"]),
            "history_limit": 50}
