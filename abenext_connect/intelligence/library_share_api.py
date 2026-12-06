"""Explicit snapshot sharing into the existing membership-scoped portal.

Only approved, current direct originals are eligible. No inherited access,
future automatic grants, public links, or entitlement activation.
"""
import frappe
from frappe.utils import now_datetime

from abenext_connect import customer_api as c, portal_admin as portal, portal_policy
from abenext_connect.finance import desktop_probe as probe
from . import draft_api as drafts, folder_api as folders

MAX_SHARE = 25


def _snapshot(cfg, folder):
    folders.require_folder(cfg.name, folder)
    revision = str(cfg.modified)
    rows = frappe.get_all(drafts.DOCTYPE, filters={"configuration": cfg.name,
                        "configuration_revision": revision, "review_status": "Approved for review",
                        "library_recycled_at": ["is", "not set"],
                        "library_folder": folder if folder else ["is", "not set"]},
                        fields=["name", "original_name", "library_name"],
                        order_by="name asc", limit_page_length=MAX_SHARE+1)
    if len(rows)>MAX_SHARE:
        frappe.throw("Share up to 25 approved originals per folder snapshot.", frappe.ValidationError)
    return rows


def _members(cfg):
    company = frappe.db.get_value(c.COMPANY, {"configuration": cfg.name, "enabled": 1}, "name")
    if not company:
        return []
    rows = frappe.get_all(c.MEMBER, filters={"company_scope": company, "enabled": 1},
                          fields=["name", "member"], order_by="member asc", limit_page_length=100)
    result = []
    for row in rows:
        try:
            _, scope, member = portal._context(row.name)
        except frappe.PermissionError:
            continue
        if scope.configuration == cfg.name:
            result.append({"name": member.name, "user": member.member})
    return result


@frappe.whitelist(methods=["GET"])
def preview(configuration, folder=""):
    cfg = drafts._config(configuration)
    return {"documents": _snapshot(cfg, folder), "members": _members(cfg),
            "portal_live": False}


@frappe.whitelist(methods=["POST"])
def share(configuration, folder, membership, portal_folder_name, documents, confirmation):
    cfg = drafts._config(configuration)
    if confirmation != "EXPLICIT_APPROVED_FOLDER_SNAPSHOT":
        frappe.throw("Confirm sharing these exact approved originals.", frappe.ValidationError)
    if not isinstance(documents, list) or not 1<=len(documents)<=MAX_SHARE or any(
        not probe._valid(name,64) for name in documents
    ) or len(set(documents))!=len(documents):
        frappe.throw("Invalid document selection.", frappe.ValidationError)
    title = drafts._validate(portal_policy.folder_name, portal_folder_name)
    with probe._lock():
        if str(frappe.db.get_value(probe.DOCTYPE,cfg.name,"modified"))!=str(cfg.modified):
            frappe.throw("Company configuration changed. Reload first.", frappe.ValidationError)
        customer, company, member = portal._context(membership)
        if company.configuration != cfg.name:
            frappe.throw("Recipient is outside the selected company.", frappe.PermissionError)
        current = {r.name for r in _snapshot(cfg, folder)}
        if set(documents) != current:
            frappe.throw("Folder snapshot changed. Preview again before sharing.", frappe.ValidationError)
        folder_id = c.rules.key("portal-folder", member.name, title.casefold())
        pending = []
        existing = 0
        for name in documents:
            doc = drafts._doc(name)
            if doc.configuration!=cfg.name or doc.configuration_revision!=str(cfg.modified) or doc.review_status!="Approved for review":
                frappe.throw("Document is no longer eligible for sharing.", frappe.PermissionError)
            grant = c.rules.key("grant", member.name, doc.name)
            values = {"customer":customer.name,"company_scope":company.name,"membership":member.name,
                      "draft":doc.name,"configuration_revision":doc.configuration_revision,
                      "source_digest":doc.content_digest,"enabled":1,**c._stamp()}
            if not c.rules.allows_document(member.member,customer.as_dict(),company.as_dict(),
                    member.as_dict(),{"name":grant,**values},doc.as_dict(),str(cfg.modified),c._user_enabled(member.member)):
                frappe.throw("Document and recipient scope differs.", frappe.PermissionError)
            if frappe.db.exists(c.GRANT,grant):
                # Never reactivate a revoked grant or relocate an existing grant.
                existing += 1
                continue
            pending.append((grant,values))
        if pending:
            if frappe.db.exists(portal.FOLDER,folder_id):
                frappe.throw("Choose a new portal folder name.", frappe.ValidationError)
            c._insert(portal.FOLDER,folder_id,{"customer":customer.name,"company_scope":company.name,
                      "membership":member.name,"folder_name":title,"allow_upload":0,"enabled":1,
                      "changed_by":frappe.session.user,"changed_at":now_datetime()})
            for grant,values in pending:
                c._insert(c.GRANT,grant,{**values,"folder":folder_id})
            frappe.db.commit()
    return {"created":len(pending),"existing":existing,"portal_live":False}
