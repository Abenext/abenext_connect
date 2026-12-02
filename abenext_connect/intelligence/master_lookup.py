"""Read-only suggestions from an explicitly chosen same-revision snapshot.

Snapshot metadata is not current provider verification. No automatic mapping,
customer data access, fuzzy guessing, or posting.
"""
import json
import hashlib

import frappe

from abenext_connect.finance import snapshot_api as snapshots
from abenext_connect.finance.master_import import canonical_rows, MAX_ROWS
from . import draft_api as drafts

KINDS = ("Customer", "Vendor", "Account", "Item")


@frappe.whitelist(methods=["GET"])
def list_available(name):
    doc = drafts._doc(name)
    return frappe.get_all(snapshots.DOCTYPE,
                          filters={"configuration": doc.configuration,
                                   "configuration_modified": doc.configuration_revision},
                          fields=["name", "captured_at", "row_count"],
                          order_by="creation desc", limit_page_length=20)


def _normalize(value):
    return " ".join(value.casefold().split())


@frappe.whitelist(methods=["GET"])
def search(name, snapshot, kind, query):
    doc = drafts._doc(name)
    if kind not in KINDS or not isinstance(query, str) or not 2 <= len(query.strip()) <= 140:
        frappe.throw("Choose master type and enter 2–140 characters.", frappe.ValidationError)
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
        if needle in normalized:
            matches.append({"name":record["name"], "list_id":record["list_id"],
                            "subtype":record["subtype"], "account_type":record["account_type"],
                            "exact":normalized == needle})
    matches.sort(key=lambda r:(not r["exact"], r["name"].casefold(),r["list_id"]))
    return {"matches":matches[:25], "more":len(matches)>25, "captured_at":str(snap.captured_at),
            "verified_live":False}
