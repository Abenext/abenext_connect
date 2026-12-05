"""Administrator-only logical folders; never move original bytes or review records."""
import hashlib
import unicodedata

import frappe

from abenext_connect.finance import desktop_probe as probe
from . import draft_api as drafts

DOCTYPE = "Abenext Connect Document Folder"
MAX_FOLDERS = 200
MAX_DEPTH = 8


def clean_name(value):
    if not isinstance(value, str):
        raise ValueError("Enter a folder name.")
    value = unicodedata.normalize("NFC", value.strip())
    if not 1 <= len(value) <= 80 or value in (".", "..") or any(
        ch in '/\\:*?"<>|' or unicodedata.category(ch).startswith("C") for ch in value
    ):
        raise ValueError("Use a folder name of 1–80 characters without path separators or special characters.")
    return value


def folder_id(configuration, parent, label):
    return hashlib.sha256(
        "\0".join((configuration, parent, label.casefold())).encode("utf-8")
    ).hexdigest()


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
                          fields=["name", "parent_folder", "folder_name", "depth", "modified"],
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
        name = folder_id(cfg.name, parent, label)
        if frappe.db.exists(DOCTYPE, name):
            frappe.throw("A folder with this name already exists here.", frappe.ValidationError)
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
            frappe.db.commit()
    return {"name": name, "library_folder": target}
