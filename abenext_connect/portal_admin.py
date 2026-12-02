"""Explicit per-membership logical portal folders and grant placement."""
import frappe
from . import customer_api as c
from . import portal_policy as policy
from .finance import desktop_probe as probe
from .intelligence import draft_api as drafts

FOLDER="Abenext Connect Portal Folder"
RECEIPT="Abenext Connect Portal Submission"


def _context(membership):
    member=c._active(c._get(c.MEMBER,membership))
    company=c._active(c._get(c.COMPANY,member.company_scope))
    customer=c._active(c._get(c.CUSTOMER,company.customer))
    if not policy.member_allowed(member.member,customer.as_dict(),company.as_dict(),member.as_dict(),c._user_enabled(member.member)):
        frappe.throw("Membership scope invalid.",frappe.PermissionError)
    return customer,company,member


@frappe.whitelist(methods=["POST"])
def save_folder(membership,folder_name,allow_upload=False,enabled=True):
    probe._admin()
    if type(allow_upload) is not bool or type(enabled) is not bool:
        frappe.throw("Invalid folder settings.",frappe.ValidationError)
    title=drafts._validate(policy.folder_name,folder_name)
    with probe._lock():
        customer,company,member=_context(membership)
        name=c.rules.key("portal-folder",member.name,title.casefold())
        values={"customer":customer.name,"company_scope":company.name,"membership":member.name,
            "folder_name":title,"allow_upload":int(allow_upload),"enabled":int(enabled),
            "changed_by":frappe.session.user,"changed_at":frappe.utils.now_datetime()}
        if frappe.db.exists(FOLDER,name):
            frappe.db.set_value(FOLDER,name,values)
        else:
            c._insert(FOLDER,name,values)
        frappe.db.commit()
    return {"name":name,"folder_name":title,"enabled":enabled,"allow_upload":allow_upload}


@frappe.whitelist(methods=["GET"])
def folders(membership):
    probe._admin()
    customer,company,member=_context(membership)
    return frappe.get_all(FOLDER,filters={"membership":member.name,"customer":customer.name,"company_scope":company.name},
        fields=["name","folder_name","enabled","allow_upload"],order_by="folder_name asc",limit_page_length=100)


@frappe.whitelist(methods=["POST"])
def place_grant(grant,folder=None):
    probe._admin()
    with probe._lock():
        row=c._active(c._get(c.GRANT,grant))
        customer,company,member=_context(row.membership)
        if row.customer!=customer.name or row.company_scope!=company.name:
            frappe.throw("Document scope differs.",frappe.PermissionError)
        if folder:
            record=c._get(FOLDER,folder)
            if not policy.folder_allowed(record.as_dict(),customer.as_dict(),company.as_dict(),member.as_dict()):
                frappe.throw("Folder belongs to a different membership.",frappe.PermissionError)
        c.permitted_original(row.name,member.member)
        frappe.db.set_value(c.GRANT,row.name,"folder",folder or "")
        frappe.db.commit()
    return {"placed":True}
