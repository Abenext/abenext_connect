"""Prepare authenticated portal access only, never a bearer link or send."""
import frappe
from frappe.utils import now_datetime
from abenext_connect import customer_api as c, portal_admin, entitlements
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.files import storage_api as storage
from . import api

DOCTYPE="Abenext Connect Delivery Plan"


def _view(row):
    return {"name":row.name,"recipient_user":row.recipient_user,"draft":row.draft,"status":row.status,
            "portal_path":"/connect-client","delivery_enabled":False,"public_file_url":False}


@frappe.whitelist(methods=["POST"])
def prepare(company_scope,grant,confirmation):
    probe._admin()
    if confirmation!="CONFIRM_AUTHENTICATED_PORTAL_RECIPIENT":
        frappe.throw("Confirm exact portal recipient.",frappe.ValidationError)
    with probe._lock():
        owner,company,cfg=api._scope(company_scope)
        record=c._active(c._get(c.GRANT,grant))
        customer,member_company,member=portal_admin._context(record.membership)
        if customer.name!=owner.name or member_company.name!=company.name or record.company_scope!=company.name or record.customer!=owner.name:
            frappe.throw("Grant scope differs.",frappe.PermissionError)
        if record.folder:
            folder=c._get(portal_admin.FOLDER,record.folder)
            if not portal_admin.policy.folder_allowed(folder.as_dict(),owner.as_dict(),company.as_dict(),member.as_dict()):
                frappe.throw("Folder access differs.",frappe.PermissionError)
        doc=c.permitted_original(record.name,member.member)
        if doc.storage_customer!=owner.name or doc.storage_company!=company.name:
            frappe.throw("Verified private original required.",frappe.ValidationError)
        if not storage._operator_ready():
            frappe.throw("Private storage verification required.",frappe.ValidationError)
        storage.read_original(doc)
        identity=c.rules.key("portal-delivery-plan",record.name,doc.content_digest,str(cfg.modified),str(record.modified),str(member.modified))
        if frappe.db.exists(DOCTYPE,identity):
            return _view(c._get(DOCTYPE,identity))
        if frappe.db.count(DOCTYPE,{"company_scope":company.name})>=100:
            frappe.throw("Delivery plan limit reached.",frappe.ValidationError)
        row=c._insert(DOCTYPE,identity,{"customer":owner.name,"company_scope":company.name,
            "configuration":cfg.name,"configuration_revision":str(cfg.modified),"grant":record.name,
            "membership":member.name,"draft":doc.name,"source_digest":doc.content_digest,
            "recipient_user":member.member,"status":"Prepared - blocked","prepared_by":frappe.session.user,"prepared_at":now_datetime()})
        frappe.db.commit()
        return _view(row)


@frappe.whitelist(methods=["GET"])
def history(company_scope):
    probe._admin()
    owner,company,cfg=api._scope(company_scope)
    return [_view(c._get(DOCTYPE,row.name)) for row in frappe.get_all(DOCTYPE,filters={
        "customer":owner.name,"company_scope":company.name,"configuration":cfg.name},
        fields=["name"],order_by="creation desc",limit_page_length=100)]
