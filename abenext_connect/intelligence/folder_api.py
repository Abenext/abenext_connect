"""Administrator-only logical folders; never move original bytes or review records."""
import secrets

import frappe

from abenext_connect.finance import desktop_probe as probe
from . import draft_api as drafts
from .folder_policy import clean_name, clean_file_name

DOCTYPE = "Abenext Connect Document Folder"
MAX_FOLDERS = 200
MAX_DEPTH = 8


def require_folder(configuration, name):
    if name == "":
        return None
    if not isinstance(name, str) or not probe._valid(name, 64):
        frappe.throw("Invalid folder.", frappe.ValidationError)
    row = frappe.db.get_value(DOCTYPE, {"name": name, "configuration": configuration},
                              ["name", "parent_folder", "folder_name", "depth"], as_dict=True)
    if not row:
        frappe.throw("Folder is outside the selected company.", frappe.PermissionError)
    return row


@frappe.whitelist(methods=["GET"])
def list_folders(configuration):
    cfg = drafts._config(configuration)
    return frappe.get_all(DOCTYPE, filters={"configuration": cfg.name},
                          fields=["name", "parent_folder", "folder_name", "depth", "modified", "owner"],
                          order_by="folder_name asc", limit_page_length=MAX_FOLDERS)


@frappe.whitelist(methods=["POST"])
def create(configuration, folder_name, parent=""):
    cfg = drafts._config(configuration)
    label = drafts._validate(clean_name, folder_name)
    with probe._lock():
        if str(frappe.db.get_value(probe.DOCTYPE, cfg.name, "modified")) != str(cfg.modified):
            frappe.throw("Company configuration changed. Reload first.", frappe.ValidationError)
        root = require_folder(cfg.name, parent)
        depth = int(root.depth) + 1 if root else 1
        if depth > MAX_DEPTH:
            frappe.throw("Folder depth limit reached.", frappe.ValidationError)
        _unique_folder_name(cfg.name, parent, label)
        name = secrets.token_hex(32)
        if frappe.db.count(DOCTYPE, {"configuration": cfg.name}) >= MAX_FOLDERS:
            frappe.throw("Company folder limit reached.", frappe.ValidationError)
        frappe.get_doc({"doctype": DOCTYPE, "name": name, "configuration": cfg.name,
                        "parent_folder": parent or None, "folder_name": label,
                        "depth": depth}).insert(ignore_permissions=True, set_name=name)
        frappe.db.commit()
    return {"name": name, "folder_name": label, "parent_folder": parent, "depth": depth}


@frappe.whitelist(methods=["POST"])
def move(configuration, name, target="", expected_folder=""):
    cfg = drafts._config(configuration)
    with probe._lock():
        doc = drafts._doc(name)
        if doc.configuration != cfg.name:
            frappe.throw("Document belongs to another company.", frappe.PermissionError)
        current_revision = str(frappe.db.get_value(probe.DOCTYPE, cfg.name, "modified"))
        if current_revision != str(cfg.modified) or doc.configuration_revision != current_revision:
            frappe.throw("Company configuration changed. Reload first.", frappe.ValidationError)
        if (doc.library_folder or "") != expected_folder:
            frappe.throw("Document folder changed. Refresh files first.", frappe.ValidationError)
        require_folder(cfg.name, target)
        if target != expected_folder:
            # Placement is independent of review revision, OCR and immutable bytes.
            frappe.db.set_value(drafts.DOCTYPE, doc.name, "library_folder",
                                target or None, update_modified=False)
            from .history_api import record
            record(doc, "Moved", "Library folder changed")
            frappe.db.commit()
    return {"name": name, "library_folder": target}

def _unique_folder_name(configuration, parent, label, exclude=None):
    rows = frappe.get_all(DOCTYPE, filters={"configuration": configuration},
                          fields=["name", "parent_folder", "folder_name"],
                          limit_page_length=MAX_FOLDERS+1)
    if any(r.name != exclude and (r.parent_folder or "") == parent
           and r.folder_name.casefold() == label.casefold() for r in rows):
        frappe.throw("A folder with this name already exists here.", frappe.ValidationError)


@frappe.whitelist(methods=["POST"])
def rename_folder(configuration, name, new_name, expected_name, expected_parent=""):
    cfg = drafts._config(configuration)
    label = drafts._validate(clean_name, new_name)
    with probe._lock():
        if str(frappe.db.get_value(probe.DOCTYPE, cfg.name, "modified")) != str(cfg.modified):
            frappe.throw("Company configuration changed. Reload first.", frappe.ValidationError)
        row = require_folder(cfg.name, name)
        if not row or row.folder_name != expected_name or (row.parent_folder or "") != expected_parent:
            frappe.throw("Folder changed. Refresh files first.", frappe.ValidationError)
        _unique_folder_name(cfg.name, expected_parent, label, exclude=name)
        frappe.db.set_value(DOCTYPE, name, "folder_name", label)
        frappe.db.commit()
    return {"name": name, "folder_name": label}


@frappe.whitelist(methods=["POST"])
def rename_file(configuration, name, new_name, expected_name, expected_folder=""):
    cfg = drafts._config(configuration)
    with probe._lock():
        doc = drafts._doc(name)
        if doc.configuration != cfg.name:
            frappe.throw("Document belongs to another company.", frappe.PermissionError)
        revision = str(frappe.db.get_value(probe.DOCTYPE, cfg.name, "modified"))
        if revision != str(cfg.modified) or doc.configuration_revision != revision:
            frappe.throw("Company configuration changed. Reload first.", frappe.ValidationError)
        if (doc.library_folder or "") != expected_folder or (doc.library_name or doc.original_name) != expected_name:
            frappe.throw("Document changed. Refresh files first.", frappe.ValidationError)
        label = drafts._validate(clean_file_name, new_name, doc.original_name)
        # Only the library label changes; original filename and review evidence remain immutable.
        frappe.db.set_value(drafts.DOCTYPE, name, "library_name", label, update_modified=False)
        from .history_api import record
        record(doc, "Renamed", (doc.library_name or doc.original_name)+" → "+label)
        frappe.db.commit()
    return {"name": name, "library_name": label}
