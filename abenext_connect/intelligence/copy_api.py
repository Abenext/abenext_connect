"""Logical file copies: one original, one review, multiple library references."""
import hashlib
import secrets

import frappe

from abenext_connect.finance import desktop_probe as probe
from . import draft_api as drafts
from . import folder_api as folders
from .folder_policy import clean_name, clean_file_name

DOCTYPE = "Abenext Connect Document Shortcut"
MAX_SHORTCUTS = 500
MAX_COPY_FOLDERS = 30
MAX_COPY_FILES = 100


def _current(cfg):
    if str(frappe.db.get_value(probe.DOCTYPE, cfg.name, "modified")) != str(cfg.modified):
        frappe.throw("Company configuration changed. Reload first.", frappe.ValidationError)


def _source(cfg, name):
    # Metadata only: do not load potentially large inline originals into memory.
    if not probe._valid(name, 64):
        frappe.throw("Invalid document reference.", frappe.ValidationError)
    doc = frappe.db.get_value(drafts.DOCTYPE, {"name": name, "configuration": cfg.name,
                              "configuration_revision": str(cfg.modified)},
                              ["name", "original_name", "library_name", "library_folder",
                               "library_recycled_at"], as_dict=True)
    if not doc:
        frappe.throw("Original is outside the current company configuration.", frappe.PermissionError)
    if doc.library_recycled_at:
        frappe.throw("Document is in the recycle bin. Restore it first.", frappe.ValidationError)
    return doc


def _shortcut(cfg, name, folder):
    if not probe._valid(name, 64):
        frappe.throw("Invalid copy reference.", frappe.ValidationError)
    row = frappe.db.get_value(DOCTYPE, {"name": name, "configuration": cfg.name},
                              ["name", "source_draft", "display_name", "library_folder"], as_dict=True)
    if not row or (row.library_folder or "") != folder:
        frappe.throw("Copy is outside the selected folder.", frappe.PermissionError)
    return row


def _key(cfg, target, source):
    return hashlib.sha256("\0".join((cfg.name, target, source)).encode()).hexdigest()


def _insert(cfg, target, doc, label):
    label = drafts._validate(clean_file_name, label, doc.original_name)
    name = _key(cfg, target, doc.name)
    if frappe.db.exists(DOCTYPE, name):
        return False
    if frappe.db.count(DOCTYPE, {"configuration": cfg.name}) >= MAX_SHORTCUTS:
        frappe.throw("Company copy limit reached.", frappe.ValidationError)
    frappe.get_doc({"doctype": DOCTYPE, "name": name, "configuration": cfg.name,
                    "library_folder": target or None, "source_draft": doc.name,
                    "display_name": label}).insert(ignore_permissions=True, set_name=name)
    return True


@frappe.whitelist(methods=["GET"])
def list_copies(configuration, folder=""):
    cfg = drafts._config(configuration)
    folders.require_folder(cfg.name, folder)
    rows = frappe.get_all(DOCTYPE, filters={"configuration": cfg.name,
                          "library_folder": folder if folder else ["is", "not set"]},
                          fields=["name", "source_draft", "display_name", "owner", "modified"],
                          order_by="display_name asc", limit_page_length=MAX_SHORTCUTS)
    if not rows:
        return []
    sources = frappe.get_all(drafts.DOCTYPE, filters={"name": ["in", list({r.source_draft for r in rows})],
                             "configuration": cfg.name, "configuration_revision": str(cfg.modified),
                             "library_recycled_at": ["is", "not set"]},
                             fields=["name", "byte_count", "review_status", "ocr_status"],
                             limit_page_length=MAX_SHORTCUTS)
    by_name = {r.name: r for r in sources}
    return [{**dict(r), "byte_count": by_name[r.source_draft].byte_count,
             "review_status": by_name[r.source_draft].review_status,
             "ocr_status": by_name[r.source_draft].ocr_status}
            for r in rows if r.source_draft in by_name]


@frappe.whitelist(methods=["GET"])
def resolve(configuration, name, folder=""):
    cfg = drafts._config(configuration)
    folders.require_folder(cfg.name, folder)
    row = _shortcut(cfg, name, folder)
    doc = _source(cfg, row.source_draft)
    return {"name": doc.name, "display_name": row.display_name}


@frappe.whitelist(methods=["POST"])
def copy_file(configuration, name, target="", expected_folder="", shortcut=False):
    cfg = drafts._config(configuration)
    if type(shortcut) is not bool:
        frappe.throw("Invalid copy reference.", frappe.ValidationError)
    with probe._lock():
        _current(cfg)
        folders.require_folder(cfg.name, target)
        folders.require_folder(cfg.name, expected_folder)
        row = _shortcut(cfg, name, expected_folder) if shortcut else None
        doc = _source(cfg, row.source_draft if row else name)
        if not row and (doc.library_folder or "") != expected_folder:
            frappe.throw("Document folder changed. Refresh files first.", frappe.ValidationError)
        if target == expected_folder or target == (doc.library_folder or ""):
            frappe.throw("Choose a different folder without the original.", frappe.ValidationError)
        created = _insert(cfg, target, doc, row.display_name if row else doc.library_name or doc.original_name)
        frappe.db.commit()
    return {"created": created}


@frappe.whitelist(methods=["POST"])
def remove_copy(configuration, name, folder=""):
    cfg = drafts._config(configuration)
    with probe._lock():
        _current(cfg)
        _shortcut(cfg, name, folder)
        frappe.delete_doc(DOCTYPE, name, ignore_permissions=True)
        frappe.db.commit()
    return {"removed": True}


@frappe.whitelist(methods=["POST"])
def copy_folder(configuration, name, target="", expected_parent="", new_name=""):
    """Copy a bounded subtree and its current files as references, atomically."""
    cfg = drafts._config(configuration)
    with probe._lock():
        _current(cfg)
        root = folders.require_folder(cfg.name, name)
        parent = folders.require_folder(cfg.name, target)
        if not root or (root.parent_folder or "") != expected_parent:
            frappe.throw("Folder changed. Refresh files first.", frappe.ValidationError)
        label = drafts._validate(clean_name, new_name)
        all_folders = frappe.get_all(folders.DOCTYPE, filters={"configuration": cfg.name},
                                      fields=["name", "parent_folder", "folder_name", "depth"],
                                      limit_page_length=folders.MAX_FOLDERS+1)
        # Parent-before-child traversal, bounded even if old data is corrupt.
        tree = [root]
        seen = {root.name}
        for row in tree:
            for child in all_folders:
                if child.parent_folder == row.name:
                    if child.name in seen:
                        frappe.throw("Folder tree is invalid.", frappe.ValidationError)
                    seen.add(child.name)
                    tree.append(child)
            if len(tree) > MAX_COPY_FOLDERS:
                frappe.throw("Copy up to 30 folders at a time.", frappe.ValidationError)
        if target in seen:
            frappe.throw("Cannot copy a folder into itself or its descendants.", frappe.ValidationError)
        if len(all_folders) + len(tree) > folders.MAX_FOLDERS:
            frappe.throw("Company folder limit reached.", frappe.ValidationError)
        root_depth = int(parent.depth)+1 if parent else 1
        depths = {root.name: root_depth}
        for row in tree[1:]:
            depths[row.name] = depths[row.parent_folder]+1
        if max(depths.values()) > folders.MAX_DEPTH:
            frappe.throw("Folder depth limit reached.", frappe.ValidationError)
        folders._unique_folder_name(cfg.name, target, label)
        originals = frappe.get_all(drafts.DOCTYPE, filters={"configuration": cfg.name,
                        "configuration_revision": str(cfg.modified), "library_folder": ["in", list(seen)],
                        "library_recycled_at": ["is", "not set"]},
                        fields=["name", "library_folder", "original_name", "library_name"],
                        limit_page_length=MAX_COPY_FILES+1)
        refs = frappe.get_all(DOCTYPE, filters={"configuration": cfg.name,
                    "library_folder": ["in", list(seen)]},
                    fields=["source_draft", "library_folder", "display_name"],
                    limit_page_length=MAX_COPY_FILES+1)
        if len(originals)+len(refs) > MAX_COPY_FILES:
            frappe.throw("Copy up to 100 file references at a time.", frappe.ValidationError)
        if frappe.db.count(DOCTYPE, {"configuration": cfg.name})+len(originals)+len(refs)>MAX_SHORTCUTS:
            frappe.throw("Company copy limit reached.", frappe.ValidationError)
        # Validate all referenced originals before inserting any folders.
        files = [(r.library_folder, _source(cfg, r.name), r.library_name or r.original_name) for r in originals]
        for r in refs:
            # Recycled or stale shortcuts are not silently copied.
            files.append((r.library_folder, _source(cfg, r.source_draft), r.display_name))
        mapping = {}
        for row in tree:
            new_id = secrets.token_hex(32)
            new_parent = target if row.name == root.name else mapping[row.parent_folder]
            frappe.get_doc({"doctype": folders.DOCTYPE, "name": new_id, "configuration": cfg.name,
                            "parent_folder": new_parent or None, "folder_name": label if row.name == root.name else row.folder_name,
                            "depth": depths[row.name]}).insert(ignore_permissions=True, set_name=new_id)
            mapping[row.name] = new_id
        count = sum(_insert(cfg, mapping[folder], doc, filename) for folder, doc, filename in files)
        frappe.db.commit()
    return {"name": mapping[name], "folders": len(tree), "copies": count}
