"""Private administrator-controlled diagnostic snapshots, not live master writes."""
import hashlib
import json

import frappe
from frappe.utils import now_datetime

from . import desktop_probe as probe
from . import master_import as importer

DOCTYPE = "Abenext Connect QB Snapshot"


def _configuration(name):
    probe._admin()
    doc = frappe.get_doc(probe.DOCTYPE, name)
    doc.check_permission("read")
    return doc


def _scope(state):
    return hashlib.sha256(json.dumps(
        [state["configuration"], state["expected_path"], state["expected"].casefold(),
         sorted(state["import_state"]["kinds"])],
        ensure_ascii=False, separators=(",", ":")
    ).encode()).hexdigest()


@frappe.whitelist(methods=["POST"])
def save_snapshot(name, username):
    doc = _configuration(name)
    # Same window lock as callbacks. Re-check saved configuration revision.
    with probe._lock():
        state = probe._read(username)
        if (not state or state["configuration"] != doc.name
                or state.get("configuration_modified") != str(doc.modified)
                or state["status"] != "Snapshot complete"
                or not state.get("company_verified")):
            frappe.throw("No complete authorized snapshot is available.", frappe.ValidationError)
        result = persist_completed(state, state["run_id"] if state.get("scheduled") else username)
        frappe.db.commit()
        return result


def persist_completed(state, run_id):
    """Internal only; caller holds window lock and verifies authorized state.
    Caller commits the snapshot and any run status atomically.
    """
    if state["status"] != "Snapshot complete" or not state.get("company_verified"):
        raise ValueError("Verified complete snapshot required")
    doc = frappe.get_doc(probe.DOCTYPE, state["configuration"])
    if str(doc.modified) != state["configuration_modified"]:
        raise ValueError("Configuration changed")
    payload = state["import_state"]
    result = importer.summary(payload)
    scope = _scope(state)
    key = hashlib.sha256((scope + ":" + run_id).encode()).hexdigest()
    # Immutable capture key prevents repeat save from duplicating data.
    if frappe.db.exists(DOCTYPE, key):
        return _metadata(frappe.get_doc(DOCTYPE, key))
    previous = frappe.get_all(DOCTYPE, filters={"scope_key": scope},
                              fields=["name"], order_by="creation desc", limit_page_length=1)
    old = json.loads(frappe.get_doc(DOCTYPE, previous[0].name).rows_json) if previous else []
    changes = importer.compare(old, payload["rows"])
    row = frappe.get_doc({
        "doctype": DOCTYPE, "name": key, "configuration": doc.name,
        "scope_key": scope, "configuration_modified": str(doc.modified),
        "captured_at": now_datetime(), "content_digest": result["digest"],
        "row_count": result["total"], "counts_json": json.dumps(result["counts"]),
        "changes_json": json.dumps(changes),
        "rows_json": importer.canonical_rows(payload["rows"]).decode("utf-8"),
    })
    row.insert(ignore_permissions=True, set_name=key)
    return _metadata(row)


def _metadata(row):
    return {"name": row.name, "captured_at": str(row.captured_at),
            "total": row.row_count, "counts": json.loads(row.counts_json),
            "changes": json.loads(row.changes_json), "digest": row.content_digest}


@frappe.whitelist(methods=["GET"])
def list_snapshots(name):
    doc = _configuration(name)
    rows = frappe.get_all(DOCTYPE, filters={"configuration": doc.name},
                          fields=["name", "captured_at", "row_count", "counts_json",
                                  "changes_json", "content_digest"],
                          order_by="creation desc", limit_page_length=20)
    return [_metadata(row) for row in rows]


@frappe.whitelist(methods=["GET"])
def snapshot_rows(name, snapshot, offset=0):
    doc = _configuration(name)
    row = frappe.get_doc(DOCTYPE, snapshot)
    if row.configuration != doc.name:
        frappe.throw("Snapshot belongs to another configuration.", frappe.PermissionError)
    try:
        offset = int(offset)
    except (TypeError, ValueError):
        frappe.throw("Invalid page offset.", frappe.ValidationError)
    if not 0 <= offset <= importer.MAX_ROWS:
        frappe.throw("Invalid page offset.", frappe.ValidationError)
    data = json.loads(row.rows_json)
    return {"rows": data[offset:offset+50], "total": len(data), "offset": offset}
