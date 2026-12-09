"""Administrator-only saved master directory. No live provider call."""
import hashlib
import json
import frappe
from . import snapshot_api as snapshots, master_import as importer, master_directory
from . import online_api as online, master_request_api as requests


@frappe.whitelist(methods=["GET"])
def latest(configuration):
    cfg=snapshots._configuration(configuration)
    if cfg.provider not in ("Desktop","Online"):
        frappe.throw("Unsupported provider.",frappe.ValidationError)
    revision=str(cfg.modified)
    filters={"configuration":cfg.name}
    doctype=snapshots.DOCTYPE if cfg.provider=="Desktop" else online.SNAPSHOT
    if cfg.provider=="Online":
        # Reuse exact customer, company, realm and revision checks. No OAuth call.
        from abenext_connect import customer_api as c
        company=c._active(c._get(c.COMPANY,c.rules.key("company",cfg.name)))
        owner=c._active(c._get(c.CUSTOMER,company.customer))
        conn=online._doc(cfg,company,owner)
        if not conn.authorized:
            return {"rows":[],"counts":{},"captured_at":"","current":False,"status":"Online connection not authorized"}
        filters.update(customer=owner.name,company_scope=company.name,configuration_revision=revision,
                       realm_id=conn.realm_id,environment=conn.environment)
    found=frappe.get_all(doctype,filters=filters,fields=["name"],order_by="creation desc, name desc",limit_page_length=1)
    if not found:
        return {"rows":[],"counts":{},"captured_at":"","current":False,"status":"No saved capture"}
    snap=frappe.get_doc(doctype,found[0].name)
    if snap.configuration!=cfg.name:
        frappe.throw("Capture configuration differs.",frappe.PermissionError)
    if cfg.provider=="Online":
        _,_,_,snap,rows,counts=requests._online_snapshot(cfg,snap.name)
        current=True
    else:
        rows=json.loads(snap.rows_json);counts=json.loads(snap.counts_json)
        if not isinstance(rows,list) or len(rows)>importer.MAX_ROWS or hashlib.sha256(importer.canonical_rows(rows)).hexdigest()!=snap.content_digest:
            frappe.throw("Capture integrity failed.",frappe.ValidationError)
        current=snap.configuration_modified==revision
    if len(rows)!=snap.row_count:
        frappe.throw("Capture record count differs.",frappe.ValidationError)
    try:
        data=master_directory.project(rows,cfg.provider,counts,current,str(snap.captured_at))
    except ValueError as exc:
        frappe.throw(str(exc),frappe.ValidationError)
    action_ready=False
    if current:
        try:
            from . import master_sync_api as sync
            sync._capture(cfg.name,snap.name)
            action_ready=True
        except (ValueError,frappe.DoesNotExistError,frappe.ValidationError,frappe.PermissionError):
            pass
    return {"rows":data,"counts":counts,"captured_at":str(snap.captured_at),"current":current,"action_ready":action_ready,
            "snapshot":snap.name,"status":"Saved capture; live synchronization not verified" if current else "Historical capture; configuration changed"}
