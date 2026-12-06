"""Private library preferences and reversible recycling of unused drafts."""
import hashlib
import json

import frappe
from frappe.utils import now_datetime

from abenext_connect.finance import desktop_probe as probe
from . import draft_api as drafts
from .folder_api import require_folder

PREFERENCE = "Abenext Connect Library Preference"
MAX_FAVORITES = 200


def _preference(cfg):
    user = frappe.session.user
    key = hashlib.sha256((user + "\0" + cfg.name).encode("utf-8")).hexdigest()
    if not frappe.db.exists(PREFERENCE, key):
        return key, set()
    row = frappe.get_doc(PREFERENCE, key)
    if row.library_user != user or row.configuration != cfg.name:
        frappe.throw("Preference scope differs.", frappe.PermissionError)
    return key, set(json.loads(row.favorites_json or "[]"))


@frappe.whitelist(methods=["GET"])
def favorites(configuration):
    cfg = drafts._config(configuration)
    return sorted(_preference(cfg)[1])


@frappe.whitelist(methods=["POST"])
def set_favorite(configuration, reference, enabled):
    cfg = drafts._config(configuration)
    if type(enabled) is not bool or not isinstance(reference, str):
        frappe.throw("Invalid favorite.", frappe.ValidationError)
    with probe._lock():
        if reference.startswith("folder:"):
            if not require_folder(cfg.name, reference[7:]):
                frappe.throw("Invalid folder.", frappe.ValidationError)
        else:
            doc = drafts._doc(reference)
            if doc.configuration != cfg.name:
                frappe.throw("Document belongs to another company.", frappe.PermissionError)
        key, selected = _preference(cfg)
        if enabled:
            selected.add(reference)
        else:
            selected.discard(reference)
        if len(selected) > MAX_FAVORITES:
            frappe.throw("Favorite limit reached.", frappe.ValidationError)
        value = json.dumps(sorted(selected))
        if frappe.db.exists(PREFERENCE, key):
            frappe.db.set_value(PREFERENCE, key, "favorites_json", value)
        else:
            frappe.get_doc({"doctype": PREFERENCE, "name": key, "configuration": cfg.name,
                            "library_user": frappe.session.user, "favorites_json": value}).insert(
                                ignore_permissions=True, set_name=key)
        frappe.db.commit()
    return sorted(selected)


def _eligible(doc):
    if doc.review_status != "Draft" or doc.ocr_status in ("Queued", "Processing"):
        frappe.throw("Only drafts without active OCR can be recycled.", frappe.ValidationError)
    if frappe.db.exists("Abenext Connect Accounting Review", {"draft": doc.name}):
        frappe.throw("Review history must be retained.", frappe.ValidationError)


@frappe.whitelist(methods=["POST"])
def recycle(configuration, name, expected_revision):
    cfg = drafts._config(configuration)
    with probe._lock():
        doc = drafts._doc(name)
        if doc.configuration != cfg.name:
            frappe.throw("Document belongs to another company.", frappe.PermissionError)
        drafts._validate(drafts.policy.require_revision, int(doc.review_revision or 0), expected_revision)
        _eligible(doc)
        frappe.db.set_value(drafts.DOCTYPE, name, {"library_recycled_at": now_datetime(),
                            "library_recycled_by": frappe.session.user}, update_modified=False)
        from .history_api import record
        record(doc, "Recycled")
        frappe.db.commit()
    return {"recycled": True}


@frappe.whitelist(methods=["GET"])
def recycled(configuration):
    cfg = drafts._config(configuration)
    return frappe.get_all(drafts.DOCTYPE, filters={"configuration": cfg.name,
                          "library_recycled_at": ["is", "set"]},
                          fields=["name", "original_name", "library_name", "library_folder",
                                  "library_recycled_at", "review_revision"],
                          order_by="library_recycled_at desc", limit_page_length=100)


@frappe.whitelist(methods=["POST"])
def restore(configuration, name, expected_revision):
    cfg = drafts._config(configuration)
    with probe._lock():
        doc = drafts._doc(name, include_recycled=True)
        if doc.configuration != cfg.name:
            frappe.throw("Document belongs to another company.", frappe.PermissionError)
        if not doc.library_recycled_at:
            frappe.throw("Document is not in the recycle bin.", frappe.ValidationError)
        drafts._validate(drafts.policy.require_revision, int(doc.review_revision or 0), expected_revision)
        folder = doc.library_folder or ""
        if folder:
            require_folder(cfg.name, folder)
        frappe.db.set_value(drafts.DOCTYPE, name, {"library_recycled_at": None,
                            "library_recycled_by": None}, update_modified=False)
        from .history_api import record
        record(doc, "Restored")
        frappe.db.commit()
    return {"restored": True}
